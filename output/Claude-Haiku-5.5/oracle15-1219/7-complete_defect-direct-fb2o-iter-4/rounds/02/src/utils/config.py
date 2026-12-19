"""System configuration and persisted state management."""

import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"
DEFAULT_DATA_DIR = os.path.join(os.getcwd(), "boardgame_data")

_DEFAULTS = {
    "board_style": DEFAULT_BOARD_STYLE,
    "unfinished_game_id": None,
    "unfinished_game_type": None,
}


class ConfigManager:
    """Stores display preferences and the unfinished-battle state on disk."""

    def __init__(self, data_dir=None):
        self.data_dir = data_dir or DEFAULT_DATA_DIR
        self.config_path = os.path.join(self.data_dir, "config.json")
        self.db_path = os.path.join(self.data_dir, "boardgame.db")
        self._config = dict(_DEFAULTS)
        self.load()

    def load(self):
        """Load configuration from disk; keep defaults if unavailable."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in _DEFAULTS:
                if key in data:
                    self._config[key] = data[key]
        if self._config.get("board_style") not in BOARD_STYLES:
            self._config["board_style"] = DEFAULT_BOARD_STYLE
        return True

    def save(self):
        """Persist configuration to disk. Returns False on I/O failure."""
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._config, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self._config.get(key, default)

    def set(self, key, value):
        self._config[key] = value
        self.save()

    @property
    def board_style(self):
        style = self._config.get("board_style", DEFAULT_BOARD_STYLE)
        return style if style in BOARD_STYLES else DEFAULT_BOARD_STYLE

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.set("board_style", style)
        return True

    def mark_unfinished(self, game_id, game_type):
        """Record the battle that is in progress so it survives restarts."""
        self._config["unfinished_game_id"] = game_id
        self._config["unfinished_game_type"] = game_type
        self.save()

    def clear_unfinished(self):
        self._config["unfinished_game_id"] = None
        self._config["unfinished_game_type"] = None
        self.save()

    def get_unfinished(self):
        """Return (game_id, game_type) of the unfinished battle, or None."""
        game_id = self._config.get("unfinished_game_id")
        if game_id is None:
            return None
        return game_id, self._config.get("unfinished_game_type")

    def reset(self):
        """Revert all configuration to default state."""
        self._config = dict(_DEFAULTS)
        self.save()
