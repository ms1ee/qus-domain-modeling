"""Configuration and persistent system state management."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battles.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_DISPLAY_STYLE = "standard"
VALID_DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_MAX_PLAYER_PROFILES = 10


class ConfigManager:
    """Holds system settings and the session state used for crash recovery."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._reset_values()
        self.load()

    def _reset_values(self):
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.db_path = DEFAULT_DB_PATH
        self.last_exit_clean = True

    def load(self):
        """Load settings from the JSON config file if it exists."""
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("display_style")
        if style in VALID_DISPLAY_STYLES:
            self.display_style = style
        max_profiles = data.get("max_player_profiles")
        if isinstance(max_profiles, int) and max_profiles > 0:
            self.max_player_profiles = max_profiles
        db_path = data.get("db_path")
        if isinstance(db_path, str) and db_path:
            self.db_path = db_path
        self.last_exit_clean = bool(data.get("last_exit_clean", True))

    def save(self):
        """Persist settings to the JSON config file."""
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)

    def to_dict(self):
        return {
            "display_style": self.display_style,
            "max_player_profiles": self.max_player_profiles,
            "db_path": self.db_path,
            "last_exit_clean": self.last_exit_clean,
        }

    def get_display_style(self):
        return self.display_style

    def set_display_style(self, style):
        """Set the board display style. Returns False for unknown styles."""
        if style not in VALID_DISPLAY_STYLES:
            return False
        self.display_style = style
        self.save()
        return True

    def get_max_player_profiles(self):
        return self.max_player_profiles

    def get_db_path(self):
        return self.db_path

    def mark_session_started(self):
        """Mark that a session is running; a crash leaves this flag False."""
        self.last_exit_clean = False
        self.save()

    def mark_session_ended(self):
        """Mark a normal shutdown."""
        self.last_exit_clean = True
        self.save()

    def reset_to_defaults(self):
        """Restore default settings (the database path is preserved)."""
        db_path = self.db_path
        self._reset_values()
        self.db_path = db_path
        self.save()
