"""System configuration persisted as a JSON file."""
import json
import os

from utils.paths import data_dir

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Loads, stores and resets system settings."""

    def __init__(self, config_path=None):
        if config_path is None:
            config_path = os.path.join(data_dir(), "system_config.json")
        self.config_path = config_path
        self._settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk. Returns True if a file was read."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings.get("board_style") not in BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        return True

    def save(self):
        """Write the current settings to disk."""
        folder = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(folder, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self._settings, handle, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        self.save()

    def get_board_style(self):
        return self._settings["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            raise ValueError(f"Unknown board style: {style}")
        self._settings["board_style"] = style
        self.save()

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        self.save()
