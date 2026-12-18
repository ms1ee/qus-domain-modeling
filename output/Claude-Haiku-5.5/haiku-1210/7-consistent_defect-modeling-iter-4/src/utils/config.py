"""System configuration storage: display style, profile limits and last exit time."""

import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORAGE_DIR = os.path.join(PROJECT_ROOT, "storage")
DEFAULT_CONFIG_PATH = os.path.join(STORAGE_DIR, "system_config.json")
DEFAULT_DB_PATH = os.path.join(STORAGE_DIR, "battles.db")
DISPLAY_STYLES = ("compact", "standard", "expanded")
MAX_PLAYER_PROFILES = 10

DEFAULT_SETTINGS = {
    "displayStyle": "standard",
    "maxPlayerProfiles": MAX_PLAYER_PROFILES,
    "lastExitTime": None,
}


class ConfigManager:
    """Loads and stores system-level settings in a JSON file."""

    def __init__(self, config_path=DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk. Returns False when no valid file is available."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self.settings[key] = data[key]
        if self.settings.get("displayStyle") not in DISPLAY_STYLES:
            self.settings["displayStyle"] = DEFAULT_SETTINGS["displayStyle"]
        return True

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get_display_style(self):
        return self.settings["displayStyle"]

    def set_display_style(self, style):
        """Set board display style: compact / standard / expanded."""
        if style not in DISPLAY_STYLES:
            return False
        self.settings["displayStyle"] = style
        return True

    def get_max_player_profiles(self):
        return int(self.settings.get("maxPlayerProfiles", MAX_PLAYER_PROFILES))

    def get_last_exit_time(self):
        return self.settings.get("lastExitTime")

    def set_last_exit_time(self, timestamp):
        self.settings["lastExitTime"] = timestamp

    def reset_to_defaults(self):
        """Restore default settings in memory (call save() to persist)."""
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
