"""System configuration persistence (board display style, player limit)."""

import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {
    "board_style": "standard",
    "max_players": 50,
}


def _default_config_path():
    project_root = os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )
    return os.path.join(project_root, "data", "config.json")


class ConfigManager:
    """Stores and retrieves system settings, persisted as a JSON file."""

    def __init__(self, config_path=None):
        if config_path is None:
            config_path = _default_config_path()
        self.config_path = config_path
        self._settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from file. Invalid or missing files keep defaults."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self._settings["board_style"] = style
        max_players = data.get("max_players")
        if isinstance(max_players, int) and not isinstance(max_players, bool):
            if 1 <= max_players <= 1000:
                self._settings["max_players"] = max_players
        return True

    def save(self):
        """Write settings to file. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value

    def get_board_style(self):
        return self._settings["board_style"]

    def set_board_style(self, style):
        """Set the board display style. Returns False for unknown styles."""
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        return True

    def get_max_players(self):
        return self._settings["max_players"]

    def reset(self):
        """Restore default settings and persist them."""
        self._settings = dict(DEFAULT_SETTINGS)
        self.save()
