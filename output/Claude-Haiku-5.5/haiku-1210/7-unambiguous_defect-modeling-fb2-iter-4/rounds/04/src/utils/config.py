"""Application configuration management."""
import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"
DEFAULT_DB_PATH = os.path.join("data", "battle_data.db")
DEFAULT_MAX_PLAYERS = 100
DEFAULT_SNAPSHOT_INTERVAL = 5


class ConfigManager:
    """Holds runtime settings with defaults; can persist them as JSON."""

    def __init__(self):
        self.max_players = DEFAULT_MAX_PLAYERS
        self.snapshot_interval = DEFAULT_SNAPSHOT_INTERVAL
        self._board_style = DEFAULT_BOARD_STYLE
        self._db_path = DEFAULT_DB_PATH

    def reset_to_defaults(self):
        """Restore the default settings (the database location is kept)."""
        self.max_players = DEFAULT_MAX_PLAYERS
        self.snapshot_interval = DEFAULT_SNAPSHOT_INTERVAL
        self._board_style = DEFAULT_BOARD_STYLE

    def get_board_style(self):
        return self._board_style

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._board_style = style
        return True

    def get_db_path(self):
        return self._db_path

    def to_dict(self):
        return {
            "board_style": self._board_style,
            "max_players": self.max_players,
            "snapshot_interval": self.snapshot_interval,
        }

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)

    def load(self, path):
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        style = data.get("board_style", self._board_style)
        if style in BOARD_STYLES:
            self._board_style = style
        self.max_players = int(data.get("max_players", self.max_players))
        self.snapshot_interval = int(data.get("snapshot_interval", self.snapshot_interval))
        return True
