"""System configuration management: board style, storage path and last-exit state."""

import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNTIME_DIR = os.path.join(PROJECT_ROOT, "runtime")
DEFAULT_CONFIG_PATH = os.path.join(RUNTIME_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(RUNTIME_DIR, "boardgame.db")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"


class ConfigManager:
    """Loads, stores and persists system settings."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = self._default_settings()
        self._load()

    @staticmethod
    def _default_settings():
        return {
            "board_style": DEFAULT_BOARD_STYLE,
            "db_path": DEFAULT_DB_PATH,
            "unfinished_game_ids": [],
        }

    def _load(self):
        if not os.path.isfile(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        if data.get("board_style") in BOARD_STYLES:
            self._settings["board_style"] = data["board_style"]
        if isinstance(data.get("db_path"), str) and data["db_path"]:
            self._settings["db_path"] = data["db_path"]
        ids = data.get("unfinished_game_ids")
        if isinstance(ids, list):
            self._settings["unfinished_game_ids"] = [
                int(i) for i in ids if isinstance(i, int) and not isinstance(i, bool)
            ]

    def save(self):
        """Persist current settings to the configuration file."""
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self._settings, fh, ensure_ascii=False, indent=2)

    def get_board_style(self):
        return self._settings["board_style"]

    def set_board_style(self, style):
        """Set the board display style. Returns True when the style is valid."""
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        return True

    def get_db_path(self):
        return self._settings["db_path"]

    def record_unfinished_game_ids(self, game_ids):
        """Remember unfinished battles present when the system last exited."""
        self._settings["unfinished_game_ids"] = [int(i) for i in game_ids]

    def get_unfinished_game_ids(self):
        return list(self._settings["unfinished_game_ids"])

    def reset_to_defaults(self):
        """Revert all settings to their default state and persist them."""
        self._settings = self._default_settings()
        try:
            self.save()
        except OSError:
            pass
