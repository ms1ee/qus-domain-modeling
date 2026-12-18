"""Persistent system configuration and state (board style, unfinished battle, exit time)."""
import json
import os
import tempfile
import time

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
DB_FILE = os.path.join(DATA_DIR, "boardgame.db")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_STYLE = "standard"


def _choose_config_path():
    """Uses the project data directory when writable, otherwise a temporary directory."""
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        if os.access(DATA_DIR, os.W_OK):
            return CONFIG_FILE
    except OSError:
        pass
    return os.path.join(tempfile.gettempdir(), "boardgame_config.json")


class ConfigManager:
    def __init__(self):
        self.config_path = _choose_config_path()
        self.board_style = DEFAULT_STYLE
        self.unfinished_battle_id = None
        self.last_exit_time = None
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("board_style", DEFAULT_STYLE)
        self.board_style = style if style in BOARD_STYLES else DEFAULT_STYLE
        self.unfinished_battle_id = data.get("unfinished_battle_id")
        self.last_exit_time = data.get("last_exit_time")

    def save(self):
        data = {
            "board_style": self.board_style,
            "unfinished_battle_id": self.unfinished_battle_id,
            "last_exit_time": self.last_exit_time,
        }
        try:
            directory = os.path.dirname(self.config_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except OSError:
            # Persistence of configuration is best-effort; keep in-memory state.
            pass

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.board_style = style
        self.save()
        return True

    def set_unfinished_battle(self, game_id):
        self.unfinished_battle_id = game_id
        self.save()

    def mark_exit(self):
        self.last_exit_time = time.time()
        self.save()

    def reset(self):
        self.board_style = DEFAULT_STYLE
        self.unfinished_battle_id = None
        self.last_exit_time = None
        self.save()
