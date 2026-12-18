"""System configuration management with JSON persistence."""

import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "minimax_depth": 2,
    "tip_recent_moves": 10,
}

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_CONFIG_PATH = os.path.join(_PROJECT_ROOT, "data", "system_config.json")


class ConfigManager:
    """Holds system settings such as the board display style."""

    def __init__(self):
        self.config_path = DEFAULT_CONFIG_PATH
        self._settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self) -> bool:
        """Load settings from disk. Returns True when a file was read."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings.get("board_style") not in BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        return True

    def save(self) -> bool:
        """Persist settings to disk. Returns True on success."""
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value) -> bool:
        self._settings[key] = value
        return self.save()

    def get_board_style(self) -> str:
        style = self._settings.get("board_style", "standard")
        return style if style in BOARD_STYLES else "standard"

    def set_board_style(self, style) -> bool:
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        return self.save()

    def reset_to_defaults(self) -> bool:
        self._settings = dict(DEFAULT_SETTINGS)
        return self.save()
