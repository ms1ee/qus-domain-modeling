"""Persistent system configuration (board display style, clean-exit state)."""

import json
import os

DEFAULT_CONFIG_PATH = "board_game_config.json"
VALID_BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {
    "board_style": "standard",
    "clean_exit": True,
}


class ConfigManager:
    """Loads and stores system settings in a small JSON file."""

    def __init__(self, config_path=DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk; missing or broken files fall back to defaults."""
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self.settings[key] = data[key]
        if self.settings.get("board_style") not in VALID_BOARD_STYLES:
            self.settings["board_style"] = DEFAULT_SETTINGS["board_style"]

    def save(self):
        """Write settings to disk. Returns True on success."""
        try:
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        return self.save()

    def get_board_style(self):
        return self.settings.get("board_style", DEFAULT_SETTINGS["board_style"])

    def set_board_style(self, style):
        """Set display style ('compact', 'standard' or 'expanded')."""
        if style not in VALID_BOARD_STYLES:
            return False
        return self.set("board_style", style)

    def set_clean_exit(self, flag):
        """Record whether the last session ended normally."""
        return self.set("clean_exit", bool(flag))

    def was_clean_exit(self):
        return bool(self.settings.get("clean_exit", True))

    def reset(self):
        """Restore default settings."""
        self.settings = dict(DEFAULT_SETTINGS)
        return self.save()
