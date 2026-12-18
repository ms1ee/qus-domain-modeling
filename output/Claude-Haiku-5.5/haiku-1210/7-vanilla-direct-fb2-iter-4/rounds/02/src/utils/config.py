"""System configuration and persisted state (board style, unfinished battle)."""
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"


class ConfigManager:
    """Holds system settings and the state of an unfinished battle.

    Settings are persisted as JSON in the data directory. Nothing is written
    to disk until a setter or save method is called.
    """

    def __init__(self, data_dir=None):
        self.data_dir = data_dir or DEFAULT_DATA_DIR
        self.config_path = os.path.join(self.data_dir, "system_state.json")
        self.db_path = os.path.join(self.data_dir, "battles.db")
        self.board_style = DEFAULT_BOARD_STYLE
        self.unfinished_game = None
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self.board_style = style
        game = data.get("unfinished_game")
        if isinstance(game, dict):
            self.unfinished_game = game

    def save(self):
        """Persist settings to disk. Returns True on success."""
        data = {
            "board_style": self.board_style,
            "unfinished_game": self.unfinished_game,
        }
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            tmp_path = self.config_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.config_path)
            return True
        except OSError:
            return False

    def get_board_style(self):
        return self.board_style

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.board_style = style
        self.save()
        return True

    def save_unfinished_game(self, state):
        self.unfinished_game = dict(state)
        self.save()

    def load_unfinished_game(self):
        if not self.unfinished_game:
            return None
        return dict(self.unfinished_game)

    def clear_unfinished_game(self):
        self.unfinished_game = None
        self.save()

    def reset_to_default(self):
        self.board_style = DEFAULT_BOARD_STYLE
        self.unfinished_game = None
        self.save()
