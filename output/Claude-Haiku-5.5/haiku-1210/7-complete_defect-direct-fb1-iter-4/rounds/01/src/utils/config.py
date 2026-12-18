"""Persistent system configuration (board display style and related settings)."""

import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_CONFIG = {"board_style": "standard"}
CONFIG_FILE_NAME = ".board_game_config.json"


class ConfigManager:
    """Stores user preferences in a small JSON file in the user's home directory."""

    def __init__(self):
        self._path = os.path.join(os.path.expanduser("~"), CONFIG_FILE_NAME)
        self._config = dict(DEFAULT_CONFIG)
        self._load()

    def _load(self):
        try:
            with open(self._path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_CONFIG:
                if key in data:
                    self._config[key] = data[key]
        if self._config.get("board_style") not in BOARD_STYLES:
            self._config["board_style"] = DEFAULT_CONFIG["board_style"]

    def _save(self):
        try:
            with open(self._path, "w", encoding="utf-8") as handle:
                json.dump(self._config, handle, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key, default=None):
        return self._config.get(key, default)

    def set(self, key, value):
        """Set a configuration value. Returns False if the value is invalid."""
        if key == "board_style" and value not in BOARD_STYLES:
            return False
        self._config[key] = value
        self._save()
        return True

    def get_board_style(self):
        return self._config.get("board_style", DEFAULT_CONFIG["board_style"])

    def set_board_style(self, style):
        return self.set("board_style", style)

    def cycle_board_style(self):
        """Switch to the next board style (compact -> standard -> expanded -> compact)."""
        current = self.get_board_style()
        index = BOARD_STYLES.index(current)
        new_style = BOARD_STYLES[(index + 1) % len(BOARD_STYLES)]
        self.set_board_style(new_style)
        return new_style

    def reset_to_default(self):
        self._config = dict(DEFAULT_CONFIG)
        self._save()
