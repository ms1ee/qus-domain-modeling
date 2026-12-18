"""Persistent system configuration (board style, last exit time)."""
import json
import os
import time

DEFAULT_CONFIG_PATH = "board_game_config.json"
BOARD_STYLES = ("compact", "standard", "expanded")


class ConfigManager:
    """Loads and saves system settings stored as a JSON file."""

    DEFAULTS = {
        "board_style": "standard",
        "last_exit_time": None,
    }

    def __init__(self, config_path=DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self.settings = dict(self.DEFAULTS)
        self.load()

    def load(self):
        """Load settings from disk; invalid or missing files fall back to defaults."""
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key in self.DEFAULTS:
                if key in data:
                    self.settings[key] = data[key]
        if self.settings.get("board_style") not in BOARD_STYLES:
            self.settings["board_style"] = self.DEFAULTS["board_style"]

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        if key == "board_style" and value not in BOARD_STYLES:
            raise ValueError("Unknown board style: %r" % (value,))
        self.settings[key] = value
        self.save()

    def get_board_style(self):
        return self.settings.get("board_style", "standard")

    def set_board_style(self, style):
        self.set("board_style", style)

    def mark_exit(self):
        """Record the time of the last system exit."""
        self.settings["last_exit_time"] = time.time()
        self.save()

    def reset(self):
        """Restore default settings."""
        self.settings = dict(self.DEFAULTS)
        self.save()
