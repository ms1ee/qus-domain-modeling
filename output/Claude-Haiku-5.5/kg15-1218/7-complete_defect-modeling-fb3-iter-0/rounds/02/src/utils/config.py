"""System configuration management (board display style, default state, last exit time)."""

import json
import os


class ConfigManager:
    """Stores and persists system-level configuration as a small JSON file."""

    VALID_STYLES = ("compact", "standard", "expanded")
    DEFAULT_STYLE = "standard"
    DEFAULT_DB_PATH = "battle_records.db"

    def __init__(self, config_path="system_config.json"):
        self.config_path = config_path
        self.board_display_style = self.DEFAULT_STYLE
        self.default_state = True
        self.db_path = self.DEFAULT_DB_PATH
        self.last_exit_time = None
        self.load()

    # ------------------------------------------------------------------
    # Board style
    # ------------------------------------------------------------------
    def get_board_style(self):
        return self.board_display_style

    def set_board_style(self, style):
        """Switch board display style. Returns True on success."""
        normalized = (style or "").strip().lower()
        if normalized not in self.VALID_STYLES:
            return False
        self.board_display_style = normalized
        self.default_state = False
        return True

    # ------------------------------------------------------------------
    # Lobby state
    # ------------------------------------------------------------------
    def set_last_exit_time(self, timestamp):
        self.last_exit_time = timestamp

    def reset_to_defaults(self):
        """Restore configuration to default state."""
        self.board_display_style = self.DEFAULT_STYLE
        self.default_state = True
        self.last_exit_time = None

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self):
        return {
            "board_display_style": self.board_display_style,
            "default_state": self.default_state,
            "last_exit_time": self.last_exit_time,
        }

    def load(self):
        """Load configuration from file if it exists. Returns True when loaded."""
        if not self.config_path or not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_display_style")
        if style in self.VALID_STYLES:
            self.board_display_style = style
        self.default_state = bool(data.get("default_state", True))
        self.last_exit_time = data.get("last_exit_time")
        return True

    def save(self):
        """Persist configuration to file. Returns True on success."""
        if not self.config_path:
            return False
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True
