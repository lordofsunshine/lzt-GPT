import time

import requests
from loguru import logger

from utils.text_processor import has_forbidden_content


class TelegramApprover:
    def __init__(self, token, chat_id, timeout=3600):
        self.base_url = f"https://api.telegram.org/bot{token}"
        self.chat_id = str(chat_id)
        self.timeout = timeout
        self.offset = None
        self.session = requests.Session()

    def _api(self, method, http_timeout=30, **params):
        try:
            response = self.session.post(f"{self.base_url}/{method}", json=params, timeout=http_timeout)
            data = response.json()
        except Exception as error:
            logger.warning(f"Telegram API {method} failed: {error}")
            return None
        if not data.get("ok"):
            logger.warning(f"Telegram API {method} error: {data.get('description')}")
            return None
        return data.get("result")

    def _is_allowed_chat(self, chat):
        return str((chat or {}).get("id")) == self.chat_id

    def _answer_callback(self, callback_id, text):
        self._api("answerCallbackQuery", callback_query_id=callback_id, text=text)

    def confirm(self, thread_id, title, source_text, answer):
        text = (
            f"Тема: {title}\n"
            f"ID: {thread_id}\n\n"
            f"Вопрос:\n{source_text[:500]}\n\n"
            f"Ответ бота:\n{answer}"
        )
        keyboard = {
            "inline_keyboard": [[
                {"text": "Отправить", "callback_data": f"send:{thread_id}"},
                {"text": "Изменить", "callback_data": f"edit:{thread_id}"},
                {"text": "Пропустить", "callback_data": f"skip:{thread_id}"},
            ]]
        }
        sent = self._api("sendMessage", chat_id=self.chat_id, text=text[:4096], reply_markup=keyboard)
        if not sent:
            return ("skip", None)

        deadline = time.time() + self.timeout
        waiting_edit = False
        while time.time() < deadline:
            updates = self._api(
                "getUpdates",
                http_timeout=35,
                offset=self.offset,
                timeout=25,
                allowed_updates=["callback_query", "message"],
            )
            if updates is None:
                time.sleep(1)
                continue
            for update in updates:
                update_id = update.get("update_id")
                if update_id is not None:
                    self.offset = max(self.offset or 0, update_id + 1)
                callback = update.get("callback_query")
                if callback:
                    message = callback.get("message") or {}
                    if not self._is_allowed_chat(message.get("chat")):
                        continue
                    data = str(callback.get("data") or "")
                    action, _, target = data.partition(":")
                    if target != str(thread_id):
                        continue
                    if action == "send":
                        self._answer_callback(callback.get("id"), "Отправляю")
                        return ("send", answer)
                    if action == "skip":
                        self._answer_callback(callback.get("id"), "Пропущено")
                        return ("skip", None)
                    if action == "edit":
                        self._answer_callback(callback.get("id"), "Пришлите новый текст")
                        waiting_edit = True
                        self._api(
                            "sendMessage",
                            chat_id=self.chat_id,
                            text="Пришлите новый текст ответа одним сообщением. Для отмены нажмите «Пропустить».",
                        )
                    continue
                message = update.get("message")
                if not message or not waiting_edit:
                    continue
                if not self._is_allowed_chat(message.get("chat")):
                    continue
                candidate = (message.get("text") or "").strip()
                if candidate.lower() in ("/skip", "пропустить"):
                    return ("skip", None)
                if not candidate:
                    continue
                if len(candidate) > 180 or candidate.count("\n") > 1 or has_forbidden_content(candidate):
                    self._api(
                        "sendMessage",
                        chat_id=self.chat_id,
                        text="Ответ не прошёл проверку: нельзя ссылки, домены, @-упоминания, BB-коды и контакты, максимум 180 символов и одна строка.",
                    )
                    continue
                return ("send", candidate)

        self._api("sendMessage", chat_id=self.chat_id, text=f"Время подтверждения темы {thread_id} истекло, тема пропущена.")
        return ("skip", None)
