"""System configuration persistence (display style, last exit state)."""

import json
import os

DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "system_config.json"
)
VALID_STYLES = ("compact", "standard", "expanded")


class ConfigManager:
    """Stores system settings as a small JSON document."""

    def __init__(self, config_path=None):
        self.config_path = os.path.abspath(config_path or DEFAULT_CONFIG_PATH)
        self._data = self._defaults()
        self._load()

    @staticmethod
    def _defaults():
        return {"board_display_style": "standard", "last_exit_battle_id": None}

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(loaded, dict):
            return
        defaults = self._defaults()
        for key in defaults:
            if key in loaded:
                self._data[key] = loaded[key]
        if self._data["board_display_style"] not in VALID_STYLES:
            self._data["board_display_style"] = "standard"

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get_display_style(self):
        return self._data["board_display_style"]

    def set_display_style(self, style):
        if style not in VALID_STYLES:
            return False
        self._data["board_display_style"] = style
        self.save()
        return True

    def get_last_exit_battle_id(self):
        return self._data["last_exit_battle_id"]

    def set_last_exit_battle_id(self, battle_id):
        self._data["last_exit_battle_id"] = battle_id
        self.save()

    def reset(self):
        """Revert all settings to their default values."""
        self._data = self._defaults()
        self.save()
