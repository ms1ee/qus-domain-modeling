"""Persistent system configuration (board style, unfinished game pointer)."""

import json
import os

VALID_BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "last_unfinished_game_id": None,
}


def _default_config_path():
    src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    project_root = os.path.dirname(src_dir)
    return os.path.join(project_root, "runtime_data", "config.json")


class ConfigManager:
    """Stores system settings as a JSON file and keeps them in memory."""

    def __init__(self, config_path=None):
        self.config_path = config_path or _default_config_path()
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key, value in data.items():
                if key in DEFAULT_SETTINGS:
                    self.settings[key] = value
        if self.settings.get("board_style") not in VALID_BOARD_STYLES:
            self.settings["board_style"] = DEFAULT_SETTINGS["board_style"]

    def save(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save()

    def get_board_style(self):
        return self.settings.get("board_style", DEFAULT_SETTINGS["board_style"])

    def set_board_style(self, style):
        """Returns True when the style is valid and has been stored."""
        if style not in VALID_BOARD_STYLES:
            return False
        self.set("board_style", style)
        return True

    def reset_to_defaults(self):
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
