from __future__ import annotations

from typing import Any

from PySide6.QtCore import QSettings


class SettingsService:
    """Small wrapper around QSettings for UI persistence."""

    def __init__(self) -> None:
        self._settings = QSettings()

    def value(self, key: str, default: Any = None, value_type: type | None = None) -> Any:
        if value_type is None:
            return self._settings.value(key, default)
        return self._settings.value(key, default, type=value_type)

    def set_value(self, key: str, value: Any) -> None:
        self._settings.setValue(key, value)
        self._settings.sync()
