import os
from pathlib import Path

import yaml

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

BASE_DIR = Path(__file__).resolve().parent.parent

if load_dotenv is not None:
    load_dotenv(BASE_DIR / ".env")


def _load_yaml():
    path = BASE_DIR / "config.yaml"
    if not path.exists():
        raise RuntimeError(f"Не найден файл конфигурации: {path}")
    with path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def _as_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _env_int(name, default):
    value = os.getenv(name)
    if value is None:
        return _as_int(default)
    return _as_int(value, _as_int(default))


def _env_float(name, default):
    value = os.getenv(name)
    if value is None:
        return _as_float(default)
    return _as_float(value, _as_float(default))


def _env_list(name, default):
    value = os.getenv(name)
    if not value:
        return list(default or [])
    return [item.strip() for item in value.split(",") if item.strip()]


raw = _load_yaml()
telegram_raw = raw.get("telegram") or {}

config = {
    "token_lolz": (os.getenv("LZT_TOKEN") or "").strip(),
    "bot_user_id": _env_int("LZT_BOT_USER_ID", raw.get("bot_user_id", 0)),
    "bot_username": (os.getenv("LZT_BOT_USERNAME") or str(raw.get("bot_username") or "")).strip(),
    "forum_id": _as_int(raw.get("forum_id", 0)),
    "sleep_start_hour": _as_int(raw.get("sleep_start_hour", 3)),
    "sleep_end_hour": _as_int(raw.get("sleep_end_hour", 6)),
    "processed_threads_limit": max(1, _as_int(raw.get("processed_threads_limit", 1000), 1000)),
    "thread_check_interval": max(1, _as_float(raw.get("thread_check_interval", 15), 15)),
    "error_delay": max(1, _as_float(raw.get("error_delay", 60), 60)),
    "request_timeout": max(1, _env_float("LZT_REQUEST_TIMEOUT", raw.get("request_timeout", 20))),
    "response_delay_min": max(0, _as_int(raw.get("response_delay_min", 10), 10)),
    "response_delay_max": max(0, _as_int(raw.get("response_delay_max", 20), 20)),
    "cooldown_min": max(0, _as_int(raw.get("cooldown_min", 260), 260)),
    "cooldown_max": max(0, _as_int(raw.get("cooldown_max", 300), 300)),
    "thread_bump_interval": max(1, _as_int(raw.get("thread_bump_interval", 64800), 64800)),
    "thread_ids_to_bump": list(raw.get("thread_ids_to_bump") or []),
    "gpt_model": (os.getenv("G4F_MODEL") or str(raw.get("gpt_model") or "gpt-4o-mini")).strip(),
    "gpt_providers": _env_list("G4F_PROVIDERS", raw.get("gpt_providers") or ["Yqcloud"]),
    "gpt_timeout": max(5, _as_float(raw.get("gpt_timeout", 60), 60)),
    "emoji_probability": _as_float(raw.get("emoji_probability", 0.5), 0.5),
    "emojis": list(raw.get("emojis") or []),
    "state_file": str(raw.get("state_file") or "state.json"),
    "log_retention": str(raw.get("log_retention") or "14 days"),
    "telegram": {
        "enabled": bool(telegram_raw.get("enabled", False)),
        "bot_token": (os.getenv("TELEGRAM_BOT_TOKEN") or str(telegram_raw.get("bot_token") or "")).strip(),
        "chat_id": (os.getenv("TELEGRAM_CHAT_ID") or str(telegram_raw.get("chat_id") or "")).strip(),
        "approval_timeout": max(30, _as_int(telegram_raw.get("approval_timeout", 3600), 3600)),
    },
}

if config["response_delay_max"] < config["response_delay_min"]:
    config["response_delay_max"] = config["response_delay_min"]

if config["cooldown_max"] < config["cooldown_min"]:
    config["cooldown_max"] = config["cooldown_min"]

settings_gpt = str(raw.get("system_prompt") or "").strip()
config["system_prompt"] = settings_gpt

headers = {
    "accept": "application/json",
    "Content-Type": "application/json",
    "Authorization": f"Bearer {config['token_lolz']}",
}


def validate_config(cfg=None):
    cfg = cfg or config
    errors = []
    if not cfg.get("token_lolz"):
        errors.append("не задан LZT_TOKEN")
    if not cfg.get("bot_user_id") or cfg["bot_user_id"] <= 0:
        errors.append("не задан bot_user_id (LZT_BOT_USER_ID или config.yaml)")
    if not cfg.get("bot_username"):
        errors.append("не задан bot_username (LZT_BOT_USERNAME или config.yaml)")
    if not cfg.get("forum_id") or cfg["forum_id"] <= 0:
        errors.append("некорректный forum_id")
    if not cfg.get("gpt_model"):
        errors.append("не задана модель gpt_model")
    if not cfg.get("gpt_providers"):
        errors.append("не заданы gpt_providers")
    bump_ids = cfg.get("thread_ids_to_bump") or []
    if not isinstance(bump_ids, list):
        errors.append("thread_ids_to_bump должен быть списком")
    else:
        for item in bump_ids:
            if isinstance(item, bool):
                errors.append(f"некорректный ID темы для бампа: {item!r}")
                continue
            try:
                value = int(item)
            except (TypeError, ValueError):
                errors.append(f"некорректный ID темы для бампа: {item!r}")
                continue
            if value <= 0:
                errors.append(f"некорректный ID темы для бампа: {item!r}")
    if not cfg.get("system_prompt") and not settings_gpt:
        errors.append("не задан system_prompt")
    telegram = cfg.get("telegram") or {}
    if telegram.get("enabled"):
        if not telegram.get("bot_token"):
            errors.append("Telegram включён, но не задан telegram.bot_token")
        if not telegram.get("chat_id"):
            errors.append("Telegram включён, но не задан telegram.chat_id")
    if errors:
        raise ValueError("; ".join(errors))
    return True
