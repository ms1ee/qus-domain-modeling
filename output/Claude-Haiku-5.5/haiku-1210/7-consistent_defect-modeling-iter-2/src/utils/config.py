"""System configuration: board display style, profile limit, and persisted state."""
import json
import time

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 10
DEFAULT_CONFIG_PATH = "boardgame_config.json"
DEFAULT_DB_PATH = "boardgame.db"


class ConfigManager:
    """Holds system settings and the state recorded at the last exit."""

    def __init__(self):
        self.board_style = DEFAULT_BOARD_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.config_path = DEFAULT_CONFIG_PATH
        self.last_exit_time = None
        self.unfinished_game_ids = []

    def get_board_style(self):
        return self.board_style

    def set_board_style(self, style):
        style = (style or "").strip().lower()
        if style not in BOARD_STYLES:
            return False
        self.board_style = style
        return True

    def reset_to_defaults(self):
        self.board_style = DEFAULT_BOARD_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.last_exit_time = None
        self.unfinished_game_ids = []

    def record_exit(self, unfinished_game_ids):
        self.unfinished_game_ids = [int(x) for x in unfinished_game_ids]
        self.last_exit_time = time.time()

    def to_dict(self):
        return {
            "board_style": self.board_style,
            "max_player_profiles": self.max_player_profiles,
            "last_exit_time": self.last_exit_time,
            "unfinished_game_ids": list(self.unfinished_game_ids),
        }

    def load(self, path=None):
        path = path or self.config_path
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        style = data.get("board_style", DEFAULT_BOARD_STYLE)
        if style in BOARD_STYLES:
            self.board_style = style
        self.max_player_profiles = int(
            data.get("max_player_profiles", DEFAULT_MAX_PLAYER_PROFILES)
        )
        self.last_exit_time = data.get("last_exit_time")
        self.unfinished_game_ids = [int(x) for x in data.get("unfinished_game_ids", [])]
        return True

    def save(self, path=None):
        path = path or self.config_path
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True
