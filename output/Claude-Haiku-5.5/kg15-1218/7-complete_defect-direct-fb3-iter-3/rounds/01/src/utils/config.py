"""Persistent system configuration management."""
import json
import os

VALID_BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_CONFIG = {
    "board_style": "standard",
    "last_exit_clean": True,
    "database_path": "board_games.db",
}


class ConfigManager:
    """Stores system settings in a small JSON file in the working directory."""

    def __init__(self, config_path=None):
        self.config_path = config_path or os.path.join(os.getcwd(), "board_game_config.json")
        self._data = dict(DEFAULT_CONFIG)
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(loaded, dict):
            for key in DEFAULT_CONFIG:
                if key in loaded:
                    self._data[key] = loaded[key]
        if self._data.get("board_style") not in VALID_BOARD_STYLES:
            self._data["board_style"] = "standard"

    def save(self):
        """Write the configuration to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value
        self.save()

    def get_board_style(self):
        return self._data.get("board_style", "standard")

    def set_board_style(self, style):
        if style not in VALID_BOARD_STYLES:
            return False
        self.set("board_style", style)
        return True

    def reset_to_defaults(self):
        self._data = dict(DEFAULT_CONFIG)
        self.save()
