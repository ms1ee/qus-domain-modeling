"""System configuration management with JSON persistence."""

import json
import os
import time

DEFAULT_CONFIG_PATH = os.path.join("data", "system_config.json")
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"
MAX_PLAYER_PROFILES = 10


class ConfigManager:
    """Stores board display style, profile limit and last exit time."""

    def __init__(self, config_path=DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self.board_style = DEFAULT_BOARD_STYLE
        self.max_player_profiles = MAX_PLAYER_PROFILES
        self.last_exit_time = None
        self.load()

    def load(self):
        """Load configuration from disk. Returns True when a file was read."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self.board_style = style
        self.last_exit_time = data.get("last_exit_time")
        return True

    def save(self):
        """Persist configuration to disk."""
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        data = {
            "board_style": self.board_style,
            "max_player_profiles": self.max_player_profiles,
            "last_exit_time": self.last_exit_time,
        }
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)

    def get_board_style(self):
        return self.board_style

    def set_board_style(self, style):
        """Set board style ('compact', 'standard' or 'expanded')."""
        if style not in BOARD_STYLES:
            return False
        self.board_style = style
        self._safe_save()
        return True

    def record_exit_time(self):
        self.last_exit_time = time.time()
        self._safe_save()

    def get_last_exit_time(self):
        return self.last_exit_time

    def reset_to_defaults(self):
        self.board_style = DEFAULT_BOARD_STYLE
        self.max_player_profiles = MAX_PLAYER_PROFILES
        self.last_exit_time = None
        self._safe_save()

    def _safe_save(self):
        try:
            self.save()
        except OSError:
            pass
