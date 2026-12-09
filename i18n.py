"""Дві мови: t("українською", "in English"). Мова задається на початку кожного запуску сторінки."""
from contextvars import ContextVar

_lang = ContextVar("lang", default="uk")


def set_lang(lang: str) -> None:
    _lang.set("en" if lang == "en" else "uk")


def t(uk: str, en: str) -> str:
    return en if _lang.get() == "en" else uk
