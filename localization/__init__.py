"""ProteinLab bilingual localization package (`zh_CN` & `en_US`)."""

from localization.manager import (
    LANGUAGE_DISPLAY_NAMES,
    SUPPORTED_LANGUAGES,
    LocalizationManager,
    i18n,
)

__all__ = [
    "LocalizationManager",
    "SUPPORTED_LANGUAGES",
    "LANGUAGE_DISPLAY_NAMES",
    "i18n",
]
