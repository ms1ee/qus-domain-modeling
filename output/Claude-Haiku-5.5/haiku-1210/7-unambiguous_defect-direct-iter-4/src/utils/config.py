"""Configuration management for the board game system."""
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data_store")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_records.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "db_path": DEFAULT_DB_PATH,
}


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk; fall back to defaults on any problem."""
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    for key in DEFAULT_SETTINGS:
                        if key in data:
                            self.settings[key] = data[key]
            except (OSError, ValueError):
                self.settings = dict(DEFAULT_SETTINGS)
        if self.settings.get("board_style") not in BOARD_STYLES:
            self.settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        return self.settings

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            tmp_path = self.config_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(self.settings, fh, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.config_path)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        return self.save()

    def get_board_style(self):
        return self.settings.get("board_style", "standard")

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        return self.set("board_style", style)

    def get_db_path(self):
        return self.settings.get("db_path", DEFAULT_DB_PATH)

    def reset(self):
        """Restore default settings."""
        self.settings = dict(DEFAULT_SETTINGS)
        return self.save()
