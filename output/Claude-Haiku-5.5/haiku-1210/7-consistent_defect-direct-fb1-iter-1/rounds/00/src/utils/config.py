"""Configuration management with JSON persistence."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DEFAULT_DATA_DIR, "battle_data.db")
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_DATA_DIR, "config.json")

BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
}


class ConfigManager:
    """Stores system settings and persists them to a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = dict(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                stored = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(stored, dict):
            for key in DEFAULT_SETTINGS:
                if key in stored:
                    self._settings[key] = stored[key]
        if self._settings.get("board_style") not in BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]

    def save(self):
        """Persist settings to disk. Returns True on success."""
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
        if key not in DEFAULT_SETTINGS:
            raise KeyError(f"unknown setting: {key}")
        if key == "board_style":
            self.set_board_style(value)
            return
        self._settings[key] = value
        self.save()

    @property
    def board_style(self):
        return self._settings["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            raise ValueError(f"invalid board style: {style}")
        self._settings["board_style"] = style
        self.save()

    def cycle_board_style(self):
        index = BOARD_STYLES.index(self.board_style)
        new_style = BOARD_STYLES[(index + 1) % len(BOARD_STYLES)]
        self.set_board_style(new_style)
        return new_style

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        self.save()
