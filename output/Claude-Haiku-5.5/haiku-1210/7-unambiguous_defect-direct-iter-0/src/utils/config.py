"""System configuration management."""
import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "display_style": "standard",
    "db_path": os.path.join("data", "game_data.db"),
    "max_players": 50,
    "flush_interval": 5,
}


class ConfigManager:
    """Holds runtime settings. Settings are persisted to JSON when a path is given."""

    def __init__(self, config_path=None):
        self._config_path = config_path
        self._settings = dict(DEFAULT_SETTINGS)
        if config_path and os.path.exists(config_path):
            self.load()

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        self.save()

    def get_display_style(self):
        return self._settings.get("display_style", "standard")

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._settings["display_style"] = style
        self.save()
        return True

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        self.save()

    def load(self):
        if not self._config_path:
            return False
        try:
            with open(self._config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self._settings[key] = data[key]
            if self._settings.get("display_style") not in DISPLAY_STYLES:
                self._settings["display_style"] = DEFAULT_SETTINGS["display_style"]
        return True

    def save(self):
        if not self._config_path:
            return False
        try:
            folder = os.path.dirname(os.path.abspath(self._config_path))
            os.makedirs(folder, exist_ok=True)
            with open(self._config_path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True
