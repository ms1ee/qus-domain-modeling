"""System configuration management with JSON persistence."""

import json
import os

CONFIG_FILE = "board_game_config.json"
MAX_STORED_PLAYERS = 10

DEFAULT_CONFIG = {
    "max_stored_players": MAX_STORED_PLAYERS,
    "display_style": "standard",
    "db_path": "board_game.db",
}

DISPLAY_STYLES = ("compact", "standard", "expanded")


class ConfigManager:
    """Stores system settings and persists them to a small JSON file."""

    def __init__(self):
        self.config_path = CONFIG_FILE
        self._settings = dict(DEFAULT_CONFIG)
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_CONFIG:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings.get("display_style") not in DISPLAY_STYLES:
            self._settings["display_style"] = DEFAULT_CONFIG["display_style"]

    def _save(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        self._save()

    def get_display_style(self):
        return self._settings.get("display_style", DEFAULT_CONFIG["display_style"])

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.set("display_style", style)
        return True

    @property
    def max_stored_players(self):
        # The player storage limit is a fixed system constant.
        return MAX_STORED_PLAYERS

    @property
    def db_path(self):
        return str(self._settings.get("db_path", DEFAULT_CONFIG["db_path"]))

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_CONFIG)
        self._save()
