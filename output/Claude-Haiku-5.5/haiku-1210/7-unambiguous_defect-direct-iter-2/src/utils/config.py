"""System configuration and persistent battle-state management."""
from __future__ import annotations

import json
import os
import time
from typing import Optional

_DEFAULT_DIR = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
)
DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"display_style": "standard"}


class ConfigManager:
    """Stores system settings, the unfinished-battle snapshot and the operation log."""

    CONFIG_FILE = "config.json"
    STATE_FILE = "current_battle.json"
    OPERATION_LOG_FILE = "operation.log"
    DB_FILE = "battle.db"

    def __init__(self, config_dir: Optional[str] = None) -> None:
        self.config_dir = os.path.abspath(config_dir or _DEFAULT_DIR)
        os.makedirs(self.config_dir, exist_ok=True)
        self._settings = dict(DEFAULT_SETTINGS)
        self._load_settings()

    # ------------------------------------------------------------------ helpers
    def _path(self, name: str) -> str:
        return os.path.join(self.config_dir, name)

    def _write_json(self, name: str, data) -> None:
        path = self._path(name)
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)

    def _load_settings(self) -> None:
        path = self._path(self.CONFIG_FILE)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    for key in DEFAULT_SETTINGS:
                        if key in data:
                            self._settings[key] = data[key]
            except (OSError, ValueError):
                self._settings = dict(DEFAULT_SETTINGS)
        if self._settings.get("display_style") not in DISPLAY_STYLES:
            self._settings["display_style"] = DEFAULT_SETTINGS["display_style"]

    def _save_settings(self) -> None:
        self._write_json(self.CONFIG_FILE, self._settings)

    # ----------------------------------------------------------------- settings
    def get_display_style(self) -> str:
        return self._settings.get("display_style", "standard")

    def set_display_style(self, style: str) -> bool:
        if style not in DISPLAY_STYLES:
            return False
        self._settings["display_style"] = style
        self._save_settings()
        return True

    def get_db_path(self) -> str:
        return self._path(self.DB_FILE)

    # ------------------------------------------------------- battle persistence
    def save_battle_state(self, state: dict) -> None:
        self._write_json(self.STATE_FILE, state)

    def load_battle_state(self) -> Optional[dict]:
        path = self._path(self.STATE_FILE)
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def clear_battle_state(self) -> None:
        path = self._path(self.STATE_FILE)
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass

    # -------------------------------------------------------------- operations
    def append_operation_log(self, text: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n"
        try:
            with open(self._path(self.OPERATION_LOG_FILE), "a", encoding="utf-8") as fh:
                fh.write(line)
        except OSError:
            pass

    def reset_to_default(self) -> None:
        self._settings = dict(DEFAULT_SETTINGS)
        self._save_settings()
        self.clear_battle_state()
        log_path = self._path(self.OPERATION_LOG_FILE)
        if os.path.exists(log_path):
            try:
                os.remove(log_path)
            except OSError:
                pass
