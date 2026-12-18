"""System configuration and recoverable state persistence (JSON file)."""
import copy
import json
import os

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(BASE_DIR, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_data.sqlite3")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "system_config.json")
BOARD_STYLES = ("compact", "standard", "expanded")


def _default_settings():
    return {
        "board_style": "standard",
        "unfinished_game": None,
        "db_path": DEFAULT_DB_PATH,
    }


class ConfigManager:
    """Stores board style, database path and the unfinished battle snapshot."""

    def __init__(self):
        self.config_path = DEFAULT_CONFIG_PATH
        self.settings = self._load()

    def _load(self):
        settings = _default_settings()
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return settings
        if isinstance(data, dict):
            for key in settings:
                if key in data:
                    settings[key] = data[key]
        if settings["board_style"] not in BOARD_STYLES:
            settings["board_style"] = "standard"
        return settings

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    # board style
    def get_board_style(self):
        return self.settings.get("board_style", "standard")

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.settings["board_style"] = style
        self.save()
        return True

    # database path
    def get_db_path(self):
        return self.settings.get("db_path") or DEFAULT_DB_PATH

    # unfinished battle persistence
    def save_unfinished_game(self, state):
        self.settings["unfinished_game"] = copy.deepcopy(state)
        self.save()

    def load_unfinished_game(self):
        state = self.settings.get("unfinished_game")
        return copy.deepcopy(state) if state else None

    def clear_unfinished_game(self):
        if self.settings.get("unfinished_game") is None:
            return
        self.settings["unfinished_game"] = None
        self.save()

    def reset_to_default(self):
        self.settings = _default_settings()
        self.save()
