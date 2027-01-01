import random
import re
import time

import requests
from loguru import logger
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ai.response_generator import ThabAIGen
from config.settings import config, headers
from utils.text_processor import has_forbidden_content, remove_markdown
from utils.time_utils import is_sleep_time

session = requests.Session()
retries = Retry(total=5, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
session.mount("https://", HTTPAdapter(max_retries=retries))


def request_with_timeout(method, url, **kwargs):
    kwargs.setdefault("timeout", config["request_timeout"])
    return getattr(session, method)(url, **kwargs)


def is_bot_mention(thread_text):
    user_id = str(config.get("bot_user_id") or "").strip()
    username = str(config.get("bot_username") or "").strip()
    if not user_id or not username or user_id == "0":
        return False
    patterns = [
        rf'data-user=["\']{re.escape(user_id)}\s*,\s*{re.escape(username)}["\']',
        rf'data-user=["\']{re.escape(username)}["\']',
        rf"/members/{re.escape(user_id)}(?:/|[\"'])",
        rf"@{re.escape(username)}\b",
    ]
    return any(re.search(pattern, thread_text or "", re.IGNORECASE) for pattern in patterns)


def get_thread_ids(params):
    try:
        response = request_with_timeout("get", "https://api.zelenka.guru/threads", params=params, headers=headers)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or "threads" not in data or data.get("errors"):
            logger.error(f"API вернул ошибку при получении тем: {data}")
            return None
        threads = data.get("threads") or []
        result = []
        for thread in threads:
            thread_id = thread.get("thread_id")
            if thread_id is None:
                continue
            try:
                result.append(int(thread_id))
            except (TypeError, ValueError):
                continue
        return result
    except (requests.RequestException, ValueError) as error:
        logger.error(f"Ошибка при получении ID тем: {error}")
        return None


def _has_media(text):
    if not text:
        return False
    return bool(re.search(r"\[(?:img|video)\]|<img\b|<video\b", text, re.IGNORECASE))


def _is_own_thread(thread):
    bot_user_id = str(config.get("bot_user_id") or "").strip()
    bot_username = str(config.get("bot_username") or "").strip().lower()
    raw_creator_id = thread.get("user_id")
    if raw_creator_id is None:
        raw_creator_id = thread.get("creator_user_id")
    raw_creator_username = thread.get("username")
    if raw_creator_username is None:
        raw_creator_username = thread.get("creator_username")
    creator_id = str(raw_creator_id or "").strip()
    creator_username = str(raw_creator_username or "").strip().lower()
    if bot_user_id and bot_user_id != "0" and creator_id == bot_user_id:
        return True
    if bot_username and creator_username and creator_username == bot_username:
        return True
    return False


def process_question(thread_id, dry_run=False, approver=None):
    if is_sleep_time():
        logger.info("Скрипт в спящем режиме. Пропускаем обработку темы.")
        return "retry"

    try:
        response = request_with_timeout("get", f"https://api.zelenka.guru/threads/{thread_id}", headers=headers)
        response.raise_for_status()
        thread = response.json().get("thread") or {}
    except requests.RequestException as error:
        logger.error(f"Ошибка при получении темы {thread_id}: {error}")
        return "retry"
    except Exception as error:
        logger.error(f"Неожиданная ошибка при получении темы {thread_id}: {error}")
        return "retry"

    if not thread:
        logger.warning(f"Тема {thread_id} не найдена, пропускаем.")
        return "skipped"

    if _is_own_thread(thread):
        logger.info(f"Тема {thread_id} создана ботом. Пропускаем.")
        return "skipped"

    first_post = thread.get("first_post") or {}
    html_body = first_post.get("message_html") or first_post.get("post_body") or ""
    plain_body = first_post.get("message_plain_text") or first_post.get("post_body_plain_text") or ""
    thread_title = thread.get("title") or thread.get("thread_title") or ""
    creator_username = thread.get("username") or thread.get("creator_username") or "unknown"
    check_text = html_body or plain_body

    if _has_media(check_text) or _has_media(plain_body):
        logger.info(f"Тема {thread_id} содержит фото или видео. Пропускаем.")
        return "skipped"

    is_mention = is_bot_mention(check_text)
    text_for_ai = plain_body or html_body
    text_lolz = f"{thread_title} {text_for_ai}".strip()
    logger.info(f"Заголовок темы: {thread_title} от {creator_username}")

    answer_bot = ThabAIGen(text_lolz, is_mention)
    if answer_bot is None:
        logger.info(f"Пропускаем тему {thread_id}: нет ответа.")
        return "skipped"

    answer_bot = remove_markdown(answer_bot).strip()
    if not answer_bot or has_forbidden_content(answer_bot):
        logger.warning(f"Ответ для темы {thread_id} отклонён проверкой безопасности.")
        return "skipped"

    if dry_run:
        logger.info(f"[DRY-RUN] Ответил бы в тему {thread_id}: {answer_bot}")
        return "dry_run"

    if approver is not None:
        decision, final_answer = approver.confirm(thread_id, thread_title, text_for_ai, answer_bot)
        if decision != "send":
            logger.info(f"Ответ для темы {thread_id} отклонён пользователем.")
            return "skipped"
        final_answer = remove_markdown(str(final_answer or "")).strip()
        if not final_answer or has_forbidden_content(final_answer):
            logger.warning(f"Изменённый ответ для темы {thread_id} не прошёл проверку.")
            return "skipped"
        answer_bot = final_answer

    delay = random.randint(config["response_delay_min"], config["response_delay_max"])
    if delay > 0:
        logger.info(f"Ожидание перед ответом: {delay} секунд")
        time.sleep(delay)

    try:
        response = request_with_timeout(
            "post",
            "https://api.zelenka.guru/posts",
            headers=headers,
            json={"thread_id": int(thread_id), "post_body": answer_bot},
        )
        response.raise_for_status()
        response_json = response.json()
        logger.info(f"Ответ API: {response_json}")
        if response_json.get("post") is not None:
            logger.success("Ответ на вопрос успешно отправлен")
            return "answered"
        logger.error(f"Ответ на вопрос не был отправлен. Ответ API: {response_json}")
        return "retry"
    except requests.RequestException as error:
        logger.error(f"Ошибка при отправке ответа в тему {thread_id}: {error}")
        return "retry"
    except Exception as error:
        logger.error(f"Неожиданная ошибка при отправке ответа в тему {thread_id}: {error}")
        return "retry"


def bump_threads():
    thread_ids = config.get("thread_ids_to_bump") or []
    if not thread_ids:
        logger.info("Список тем для бампа пуст.")
        return
    for thread_id in thread_ids:
        if is_sleep_time():
            logger.info("Скрипт в спящем режиме. Бампинг остановлен.")
            return
        url = f"https://api.zelenka.guru/threads/{thread_id}/bump"
        try:
            response = request_with_timeout("post", url, headers=headers)
            response.raise_for_status()
            info = response.json()
            if "errors" in info:
                logger.warning(f"Не удалось поднять тему {thread_id}. Причина: {str(info['errors']).strip('[]')}")
            else:
                logger.success(f"Успешно поднял тему с id {thread_id}")
        except Exception as error:
            logger.error(f"Произошла ошибка при поднятии темы {thread_id}: {error}")
        if thread_id != thread_ids[-1]:
            time.sleep(6)
    logger.info(f"Прошел {len(thread_ids)} тем. Ожидаю {config['thread_bump_interval'] // 3600} часов")
