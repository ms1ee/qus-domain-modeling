"""System configuration management (board display style, database path, limits)."""
import json
import os


class ConfigManager:
    """Stores system settings in memory and persists them to a small JSON file."""

    DISPLAY_STYLES = ("compact", "standard", "expanded")
    CONFIG_FILE = "board_game_config.json"
    DEFAULTS = {
        "display_style": "standard",
        "db_path": "battle_data.db",
        "max_players": 50,
        "cache_interval": 5,
    }

    def __init__(self, config_file=None):
        self.config_file = config_file or self.CONFIG_FILE
        self._settings = dict(self.DEFAULTS)
        self._load()

    def _load(self):
        if not os.path.exists(self.config_file):
            return
        try:
            with open(self.config_file, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        for key in self.DEFAULTS:
            if key in data:
                self._settings[key] = data[key]
        if self._settings.get("display_style") not in self.DISPLAY_STYLES:
            self._settings["display_style"] = self.DEFAULTS["display_style"]

    def save(self):
        try:
            with open(self.config_file, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        return self.save()

    def get_display_style(self):
        return self._settings.get("display_style", "standard")

    def set_display_style(self, style):
        if style not in self.DISPLAY_STYLES:
            return False
        self._settings["display_style"] = style
        self.save()
        return True

    def reset_to_defaults(self):
        self._settings = dict(self.DEFAULTS)
        self.save()
