import json
import os
import threading
from collections import deque
from pathlib import Path

from loguru import logger


def _normalize_id(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class StateStore:
    def __init__(self, path, limit):
        self.path = Path(path)
        self.limit = max(1, int(limit))
        self._lock = threading.RLock()
        self._processed = deque(maxlen=self.limit)
        self._processed_set = set()
        self._pending = []
        self._pending_set = set()
        self.initialized = False
        self._last_bump_time = 0.0
        self._load()

    def _load(self):
        if not self.path.exists():
            return
        try:
            with self.path.open("r", encoding="utf-8") as file:
                data = json.load(file) or {}
        except Exception as error:
            logger.warning(f"Не удалось прочитать состояние {self.path}: {error}")
            return
        self.initialized = bool(data.get("initialized", False))
        for item in data.get("processed_ids") or []:
            thread_id = _normalize_id(item)
            if thread_id is None or thread_id in self._processed_set:
                continue
            if len(self._processed) == self._processed.maxlen:
                removed = self._processed[0]
                self._processed_set.discard(removed)
            self._processed.append(thread_id)
            self._processed_set.add(thread_id)
        for item in data.get("pending_ids") or []:
            thread_id = _normalize_id(item)
            if thread_id is None or thread_id in self._processed_set or thread_id in self._pending_set:
                continue
            self._pending.append(thread_id)
            self._pending_set.add(thread_id)
        try:
            self._last_bump_time = float(data.get("last_bump_time") or 0)
        except (TypeError, ValueError):
            self._last_bump_time = 0.0

    def _save_locked(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "initialized": self.initialized,
            "processed_ids": list(self._processed),
            "pending_ids": list(self._pending),
            "last_bump_time": self._last_bump_time,
        }
        tmp_path = self.path.with_name(self.path.name + ".tmp")
        with tmp_path.open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.path)

    def is_processed(self, thread_id):
        with self._lock:
            return thread_id in self._processed_set

    def is_pending(self, thread_id):
        with self._lock:
            return thread_id in self._pending_set

    def mark_baseline(self, thread_ids):
        with self._lock:
            for thread_id in thread_ids:
                thread_id = _normalize_id(thread_id)
                if thread_id is None:
                    continue
                if thread_id not in self._processed_set:
                    if len(self._processed) == self._processed.maxlen:
                        removed = self._processed[0]
                        self._processed_set.discard(removed)
                    self._processed.append(thread_id)
                    self._processed_set.add(thread_id)
            self.initialized = True
            self._save_locked()

    def add_pending(self, thread_ids):
        if isinstance(thread_ids, int):
            thread_ids = [thread_ids]
        with self._lock:
            changed = False
            for thread_id in thread_ids:
                thread_id = _normalize_id(thread_id)
                if thread_id is None:
                    continue
                if thread_id in self._processed_set or thread_id in self._pending_set:
                    continue
                self._pending.append(thread_id)
                self._pending_set.add(thread_id)
                changed = True
            if changed:
                self._save_locked()

    def mark_processed(self, thread_id):
        with self._lock:
            thread_id = _normalize_id(thread_id)
            if thread_id is None:
                return
            if thread_id in self._pending_set:
                self._pending_set.discard(thread_id)
                self._pending = [item for item in self._pending if item != thread_id]
            if thread_id not in self._processed_set:
                if len(self._processed) == self._processed.maxlen:
                    removed = self._processed[0]
                    self._processed_set.discard(removed)
                self._processed.append(thread_id)
                self._processed_set.add(thread_id)
            self._save_locked()

    def get_pending(self):
        with self._lock:
            return list(self._pending)

    @property
    def last_bump_time(self):
        with self._lock:
            return self._last_bump_time

    def set_last_bump_time(self, value):
        with self._lock:
            self._last_bump_time = float(value)
            self._save_locked()
