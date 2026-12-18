"""System configuration persistence (display style, profile limit, recovery state)."""
import json
import os
import time

DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "boardgame_config.json"
)
BOARD_STYLES = ("compact", "standard", "expanded")
MAX_PLAYER_PROFILES = 10


def _default_settings():
    return {
        "max_player_profiles": MAX_PLAYER_PROFILES,
        "board_display_style": "standard",
        "last_exit_time": None,
        "has_unfinished_battle": False,
        "unfinished_battle_id": None,
        "last_updated": time.time(),
    }


class ConfigManager:
    """Stores system settings and persists them as JSON."""

    def __init__(self, config_path=None):
        self.config_path = os.path.abspath(config_path or DEFAULT_CONFIG_PATH)
        self.settings = _default_settings()
        self.load()

    def load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            self.settings = _default_settings()
            return
        if not isinstance(data, dict):
            return
        merged = _default_settings()
        merged.update({key: value for key, value in data.items() if key in merged})
        if merged["board_display_style"] not in BOARD_STYLES:
            merged["board_display_style"] = "standard"
        self.settings = merged

    def save(self):
        self.settings["last_updated"] = time.time()
        try:
            directory = os.path.dirname(self.config_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
            return True
        except OSError:
            return False

    def get_board_style(self):
        return self.settings.get("board_display_style", "standard")

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.settings["board_display_style"] = style
        self.save()
        return True

    def get_max_player_profiles(self):
        return self.settings.get("max_player_profiles", MAX_PLAYER_PROFILES)

    def set_last_exit_time(self, timestamp=None):
        self.settings["last_exit_time"] = time.time() if timestamp is None else timestamp
        self.save()

    def get_last_exit_time(self):
        return self.settings.get("last_exit_time")

    def set_unfinished_battle(self, battle_id):
        self.settings["unfinished_battle_id"] = battle_id
        self.settings["has_unfinished_battle"] = battle_id is not None
        self.save()

    def get_unfinished_battle_id(self):
        return self.settings.get("unfinished_battle_id")

    def has_unfinished_battle(self):
        return bool(self.settings.get("has_unfinished_battle"))

    def reset_to_defaults(self):
        self.settings = _default_settings()
        self.save()
