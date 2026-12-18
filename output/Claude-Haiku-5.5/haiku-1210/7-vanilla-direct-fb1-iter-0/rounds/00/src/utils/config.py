"""Persistent system configuration management."""
import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_CONFIG = {"board_style": "standard"}
CONFIG_FILE_NAME = "boardgame_config.json"


class ConfigManager:
    """Stores display settings and other system options in a JSON file."""

    def __init__(self):
        self._path = os.path.join(os.getcwd(), CONFIG_FILE_NAME)
        self._data = dict(DEFAULT_CONFIG)
        self.load()

    @property
    def path(self):
        return self._path

    def load(self):
        """Load configuration from disk, falling back to defaults."""
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                stored = json.load(f)
        except (OSError, ValueError):
            stored = {}
        if isinstance(stored, dict):
            self._data.update(stored)
        if self._data.get("board_style") not in BOARD_STYLES:
            self._data["board_style"] = DEFAULT_CONFIG["board_style"]

    def save(self):
        """Persist configuration to disk. Returns True on success."""
        try:
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value
        return self.save()

    def get_board_style(self):
        return self._data.get("board_style", "standard")

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        return self.set("board_style", style)

    def reset(self):
        """Revert all configuration to default values."""
        self._data = dict(DEFAULT_CONFIG)
        return self.save()
