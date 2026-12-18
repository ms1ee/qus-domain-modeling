"""System configuration management (board style, database path, runtime flags)."""
import copy
import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "board_game.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "settings.json")

BOARD_STYLES = ("compact", "standard", "expanded")
BOARD_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "db_path": DEFAULT_DB_PATH,
    "clean_exit": True,
}


class ConfigManager:
    """Loads, stores and resets persistent system settings (JSON file)."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self.settings[key] = data[key]
        if self.settings.get("board_style") not in BOARD_STYLES:
            self.settings["board_style"] = "standard"

    def save(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        return self.save()

    def get_board_style(self):
        style = self.settings.get("board_style", "standard")
        return style if style in BOARD_STYLES else "standard"

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        return self.set("board_style", style)

    def get_db_path(self):
        return self.settings.get("db_path") or DEFAULT_DB_PATH

    def mark_running(self):
        """Flag the session as running; a later crash leaves this flag set."""
        self.settings["clean_exit"] = False
        return self.save()

    def mark_clean_exit(self):
        self.settings["clean_exit"] = True
        return self.save()

    def was_abnormal_exit(self):
        return not self.settings.get("clean_exit", True)

    def reset_to_defaults(self):
        """Restore default settings while keeping the runtime exit flag."""
        clean_flag = self.settings.get("clean_exit", True)
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.settings["clean_exit"] = clean_flag
        return self.save()
