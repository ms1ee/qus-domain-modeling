"""System configuration management."""
from __future__ import annotations

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORAGE_DIR = os.path.join(PROJECT_ROOT, "storage")
DEFAULT_DB_PATH = os.path.join(STORAGE_DIR, "battle_records.db")
DEFAULT_CONFIG_PATH = os.path.join(STORAGE_DIR, "config.json")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
OPERATION_LOG_PATH = os.path.join(LOG_DIR, "operations.log")

# Board display style -> spacing between adjacent cells
BOARD_STYLES = {"compact": 0, "standard": 1, "expanded": 2}
DEFAULT_BOARD_STYLE = "standard"
DEFAULT_MAX_PLAYERS = 1000
MAX_PLAYERS_LIMIT = 100000


class ConfigManager:
    """Holds system settings and persists them to a JSON file."""

    def __init__(self, config_path=DEFAULT_CONFIG_PATH, db_path=DEFAULT_DB_PATH,
                 operation_log_path=OPERATION_LOG_PATH):
        self.config_path = config_path
        self.db_path = db_path
        self.operation_log_path = operation_log_path
        self.board_style = DEFAULT_BOARD_STYLE
        self.max_players = DEFAULT_MAX_PLAYERS
        self.load()

    def load(self):
        """Load settings from file if it exists. Returns True on success."""
        if not self.config_path or not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self.board_style = style
        max_players = data.get("max_players")
        if isinstance(max_players, int) and 1 <= max_players <= MAX_PLAYERS_LIMIT:
            self.max_players = max_players
        return True

    def save(self):
        """Persist settings to file. Returns True on success."""
        try:
            folder = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(folder, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump({"board_style": self.board_style,
                           "max_players": self.max_players}, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def set_board_style(self, style):
        """Switch board display style. Returns False for unknown styles."""
        if style not in BOARD_STYLES:
            return False
        self.board_style = style
        return True

    def get_cell_spacing(self):
        return BOARD_STYLES.get(self.board_style, BOARD_STYLES[DEFAULT_BOARD_STYLE])

    def reset_to_default(self):
        self.board_style = DEFAULT_BOARD_STYLE
        self.max_players = DEFAULT_MAX_PLAYERS
