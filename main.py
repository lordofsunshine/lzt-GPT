import argparse
import queue
import random
import threading
import time

from loguru import logger

from api.forum_client import bump_threads, get_thread_ids, process_question
from api.telegram_approver import TelegramApprover
from config.settings import config, validate_config
from utils.logger import setup_logger
from utils.state import StateStore
from utils.time_utils import is_sleep_time


def _worker_loop(task_queue, state, in_progress, lock, stop_event, dry_run, approver):
    next_allowed = 0.0
    while not stop_event.is_set():
        if is_sleep_time():
            stop_event.wait(60)
            continue

        wait = next_allowed - time.time()
        if wait > 0:
            stop_event.wait(min(wait, 1.0))
            continue

        try:
            thread_id = task_queue.get(timeout=1)
        except queue.Empty:
            continue

        try:
            logger.info(f"Начинаю работать с темой: {thread_id}")
            status = process_question(thread_id, dry_run=dry_run, approver=approver)
            if status in ("answered", "skipped", "dry_run"):
                with lock:
                    state.mark_processed(thread_id)
                    in_progress.discard(thread_id)
                if status == "answered":
                    cooldown = random.randint(config["cooldown_min"], config["cooldown_max"])
                    logger.info(f"Кулдаун перед следующей темой: {cooldown} секунд")
                    next_allowed = time.time() + cooldown
            else:
                next_allowed = time.time() + min(config["error_delay"], 60.0)
                task_queue.put(thread_id)
        except Exception as error:
            logger.error(f"Ошибка обработки темы {thread_id}: {error}")
            next_allowed = time.time() + min(config["error_delay"], 60.0)
            task_queue.put(thread_id)
        finally:
            task_queue.task_done()


def _bump_loop(state, stop_event):
    while not stop_event.is_set():
        try:
            thread_ids = config.get("thread_ids_to_bump") or []
            if not thread_ids:
                stop_event.wait(60)
                continue
            now = time.time()
            if now - state.last_bump_time >= config["thread_bump_interval"]:
                if is_sleep_time():
                    stop_event.wait(60)
                    continue
                bump_threads()
                state.set_last_bump_time(time.time())
            stop_event.wait(min(config["thread_check_interval"], 60.0))
        except Exception as error:
            logger.error(f"Ошибка бампа: {error}")
            stop_event.wait(config["error_delay"])


def main():
    parser = argparse.ArgumentParser(description="Бот для zelenka.guru")
    parser.add_argument("--dry-run", action="store_true", help="Показать ответы в логе без отправки")
    args = parser.parse_args()

    setup_logger()
    try:
        validate_config()
    except ValueError as error:
        logger.error(f"Ошибка конфигурации: {error}")
        raise SystemExit(1)

    state = StateStore(config["state_file"], config["processed_threads_limit"])
    task_queue = queue.Queue()
    in_progress = set()
    lock = threading.Lock()
    stop_event = threading.Event()

    approver = None
    telegram = config["telegram"]
    if telegram["enabled"] and not args.dry_run:
        approver = TelegramApprover(
            telegram["bot_token"],
            telegram["chat_id"],
            telegram["approval_timeout"],
        )

    for thread_id in state.get_pending():
        in_progress.add(thread_id)
        task_queue.put(thread_id)

    worker = threading.Thread(
        target=_worker_loop,
        args=(task_queue, state, in_progress, lock, stop_event, args.dry_run, approver),
        daemon=True,
    )
    worker.start()

    bumper = threading.Thread(target=_bump_loop, args=(state, stop_event), daemon=True)
    bumper.start()

    logger.info("Бот запущен. Начинаю мониторинг форума." + (" Режим dry-run." if args.dry_run else ""))

    try:
        while True:
            try:
                if is_sleep_time():
                    logger.info("Скрипт в спящем режиме. Ожидание...")
                    stop_event.wait(60)
                    continue

                params = {
                    "forum_id": config["forum_id"],
                    "order": "post_date",
                    "direction": "desc",
                    "limit": 20 if not state.initialized else 10,
                }
                thread_ids_new = get_thread_ids(params)
                if thread_ids_new is None:
                    logger.warning("Не удалось получить список тем, повторяю позже.")
                    stop_event.wait(config["error_delay"])
                    continue

                if not state.initialized:
                    state.mark_baseline(thread_ids_new)
                    logger.info("Первое вхождение")
                else:
                    with lock:
                        new_threads = []
                        for thread_id in thread_ids_new:
                            if state.is_processed(thread_id) or state.is_pending(thread_id):
                                continue
                            if thread_id in in_progress:
                                continue
                            new_threads.append(thread_id)
                        if new_threads:
                            state.add_pending(new_threads)
                            in_progress.update(new_threads)
                    logger.info(f"Количество новых тем: {len(new_threads)}")
                    for thread_id in new_threads:
                        task_queue.put(thread_id)

                stop_event.wait(max(1.0, config["thread_check_interval"]))
            except Exception as error:
                logger.error(f"Ошибка в основном цикле: {error}")
                stop_event.wait(config["error_delay"])
    except KeyboardInterrupt:
        stop_event.set()
        logger.info("Бот остановлен.")


if __name__ == "__main__":
    main()
