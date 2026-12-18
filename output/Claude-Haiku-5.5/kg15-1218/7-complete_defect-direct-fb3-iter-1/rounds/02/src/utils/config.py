"""System configuration: board display style and storage settings."""
import json
import os

VALID_BOARD_STYLES = ("compact", "standard", "expanded")
BOARD_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "展开"}

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "board_game.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "db_path": DEFAULT_DB_PATH,
}


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from file if it exists. Returns True when loaded."""
        if not os.path.isfile(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        for key in DEFAULT_SETTINGS:
            if key in data:
                self._settings[key] = data[key]
        if self._settings.get("board_style") not in VALID_BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        return True

    def save(self):
        """Persist settings to file. Returns True on success."""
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
        self.save()

    def get_board_style(self):
        return self._settings.get("board_style", DEFAULT_SETTINGS["board_style"])

    def set_board_style(self, style):
        """Switch board display style. Returns False for an invalid style."""
        if style not in VALID_BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        self.save()
        return True

    def get_db_path(self):
        return self._settings.get("db_path", DEFAULT_DB_PATH)

    def reset_to_default(self):
        """Revert all settings to their default values."""
        self._settings = dict(DEFAULT_SETTINGS)
        self.save()
