"""Thread-safe bilingual localization manager (`zh_CN` / `en_US`) synced across all UIs."""

from __future__ import annotations

import threading
from typing import Callable, Dict, List, Optional

from localization.en_US import STRINGS as EN_US_STRINGS
from localization.zh_CN import STRINGS as ZH_CN_STRINGS

SUPPORTED_LANGUAGES = ("zh_CN", "en_US")
LANGUAGE_DISPLAY_NAMES = {
    "zh_CN": "中文 (简体)",
    "en_US": "English",
}

_CATALOGS: Dict[str, Dict[str, str]] = {
    "zh_CN": ZH_CN_STRINGS,
    "en_US": EN_US_STRINGS,
}


class LocalizationManager:
    """Global thread-safe i18n state & subscriber hub for PyQt5, Visual Editors, WebUI, and Monitor."""

    def __init__(self, default_lang: str = "zh_CN") -> None:
        self._lock = threading.RLock()
        self._lang = default_lang if default_lang in SUPPORTED_LANGUAGES else "zh_CN"
        self._listeners: List[Callable[[str], None]] = []

    def get_language(self) -> str:
        with self._lock:
            return self._lang

    def set_language(self, lang: str) -> str:
        normalized = lang.strip()
        if normalized.lower() in ("zh", "zh_cn", "zh-cn", "cn"):
            normalized = "zh_CN"
        elif normalized.lower() in ("en", "en_us", "en-us"):
            normalized = "en_US"
        if normalized not in SUPPORTED_LANGUAGES:
            raise ValueError(f"Unsupported language '{lang}'. Supported: {SUPPORTED_LANGUAGES}")

        with self._lock:
            changed = self._lang != normalized
            self._lang = normalized
            listeners = list(self._listeners)

        if changed:
            for cb in listeners:
                try:
                    cb(normalized)
                except Exception:
                    pass
        return normalized

    def subscribe(self, callback: Callable[[str], None]) -> None:
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def unsubscribe(self, callback: Callable[[str], None]) -> None:
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def t(self, key: str, lang: Optional[str] = None, **kwargs) -> str:
        with self._lock:
            target_lang = lang if lang in SUPPORTED_LANGUAGES else self._lang
            table = _CATALOGS.get(target_lang, ZH_CN_STRINGS)
            text = table.get(key, ZH_CN_STRINGS.get(key, key))
        if kwargs:
            try:
                return text.format(**kwargs)
            except Exception:
                return text
        return text

    def get_all_strings(self, lang: Optional[str] = None) -> Dict[str, str]:
        with self._lock:
            target_lang = lang if lang in SUPPORTED_LANGUAGES else self._lang
            return dict(_CATALOGS.get(target_lang, ZH_CN_STRINGS))


i18n = LocalizationManager(default_lang="zh_CN")
