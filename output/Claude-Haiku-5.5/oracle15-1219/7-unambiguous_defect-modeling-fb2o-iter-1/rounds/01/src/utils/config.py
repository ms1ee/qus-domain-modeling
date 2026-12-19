"""System configuration management (display style, profile limits, exit state)."""

import json
import os
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORAGE_DIR = os.path.join(PROJECT_ROOT, "storage")
DEFAULT_DB_PATH = os.path.join(STORAGE_DIR, "battle_records.db")
DEFAULT_CONFIG_PATH = os.path.join(STORAGE_DIR, "system_config.json")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 20
MIN_PLAYER_PROFILES = 2
MAX_PLAYER_PROFILES_LIMIT = 100


class ConfigManager:
    """Holds system-level settings and persists them as JSON."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._reset_values()
        self.load()

    def _reset_values(self):
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.last_exit_time = None

    def load(self):
        """Load settings from disk. Invalid or missing data falls back to defaults."""
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False

        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self.display_style = style

        max_profiles = data.get("max_player_profiles")
        if isinstance(max_profiles, int) and not isinstance(max_profiles, bool):
            if MIN_PLAYER_PROFILES <= max_profiles <= MAX_PLAYER_PROFILES_LIMIT:
                self.max_player_profiles = max_profiles

        last_exit = data.get("last_exit_time")
        if isinstance(last_exit, str):
            try:
                self.last_exit_time = datetime.fromisoformat(last_exit)
            except ValueError:
                self.last_exit_time = None
        return True

    def save(self):
        """Persist settings to disk."""
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        data = {
            "display_style": self.display_style,
            "max_player_profiles": self.max_player_profiles,
            "last_exit_time": self.last_exit_time.isoformat() if self.last_exit_time else None,
        }
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)

    def get_separator(self):
        """Return the cell separator string for the current display style."""
        return DISPLAY_SEPARATORS.get(self.display_style, " ")

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        self.save()
        return True

    def set_max_player_profiles(self, count):
        if not isinstance(count, int) or isinstance(count, bool):
            return False
        if not MIN_PLAYER_PROFILES <= count <= MAX_PLAYER_PROFILES_LIMIT:
            return False
        self.max_player_profiles = count
        self.save()
        return True

    def set_last_exit_time(self, when=None):
        self.last_exit_time = when or datetime.now()
        self.save()

    def reset(self):
        """Restore default settings and remove the stored configuration file."""
        self._reset_values()
        if os.path.exists(self.config_path):
            try:
                os.remove(self.config_path)
            except OSError:
                pass
