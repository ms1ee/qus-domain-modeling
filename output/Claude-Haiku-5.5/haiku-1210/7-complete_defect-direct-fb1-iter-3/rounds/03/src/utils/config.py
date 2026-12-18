"""Configuration management and persistent system state (including unfinished battles)."""
import copy
import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_CONFIG = {
    "board_style": "standard",
    "unfinished_battle": None,
}


class ConfigManager:
    """Stores system settings and the state of an unfinished battle as JSON.

    When no path is given the configuration only lives in memory.
    """

    def __init__(self, config_path=None):
        self.config_path = config_path
        self._data = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self):
        """Load configuration from disk. Returns True when a file was read."""
        if not self.config_path or not os.path.isfile(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
        except (OSError, ValueError):
            return False
        if isinstance(loaded, dict):
            self._data.update(loaded)
        if self._data.get("board_style") not in BOARD_STYLES:
            self._data["board_style"] = "standard"
        return True

    def save(self):
        """Persist configuration to disk. Returns True on success."""
        if not self.config_path:
            return False
        directory = os.path.dirname(os.path.abspath(self.config_path))
        try:
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return copy.deepcopy(self._data.get(key, default))

    def set(self, key, value):
        self._data[key] = copy.deepcopy(value)
        return self.save()

    @property
    def board_style(self):
        return self._data.get("board_style", "standard")

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        return self.set("board_style", style)

    def get_unfinished_battle(self):
        return copy.deepcopy(self._data.get("unfinished_battle"))

    def set_unfinished_battle(self, state):
        return self.set("unfinished_battle", state)

    def clear_unfinished_battle(self):
        return self.set("unfinished_battle", None)

    def reset(self):
        """Revert all settings and state to defaults."""
        self._data = copy.deepcopy(DEFAULT_CONFIG)
        return self.save()
