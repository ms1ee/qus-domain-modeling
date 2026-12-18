"""Configuration management with JSON persistence."""

import json
import os

DEFAULT_DATA_DIR = "boardgame_data"
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DEFAULT_DATA_DIR, "boardgame.db")
VALID_BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULTS = {
    "board_style": "standard",
    "db_path": DEFAULT_DB_PATH,
    "clean_exit": True,
}


class ConfigManager:
    """Stores system settings and the clean-exit flag in a JSON file."""

    def __init__(self, path=None):
        self.path = path or DEFAULT_CONFIG_PATH
        self._data = dict(DEFAULTS)
        self.load()

    def load(self):
        """Load settings from disk; missing or corrupt files fall back to defaults."""
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    self._data.update(loaded)
            except (OSError, json.JSONDecodeError):
                pass
        if self._data.get("board_style") not in VALID_BOARD_STYLES:
            self._data["board_style"] = DEFAULTS["board_style"]

    def save(self):
        """Persist settings to disk."""
        directory = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(directory, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value
        try:
            self.save()
        except OSError:
            pass

    def get_board_style(self):
        return self._data.get("board_style", DEFAULTS["board_style"])

    def set_board_style(self, style):
        """Switch board style. Returns False if the style is unknown."""
        if style not in VALID_BOARD_STYLES:
            return False
        self.set("board_style", style)
        return True

    @property
    def db_path(self):
        return self._data.get("db_path", DEFAULT_DB_PATH)

    def reset(self):
        """Revert all settings to defaults (the clean-exit flag is preserved)."""
        clean = self._data.get("clean_exit", True)
        self._data = dict(DEFAULTS)
        self._data["clean_exit"] = clean
        try:
            self.save()
        except OSError:
            pass
