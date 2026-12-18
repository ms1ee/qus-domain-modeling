"""System configuration management (board display style and other settings)."""

import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
# Extra spaces added between board cells for each display style.
STYLE_EXTRA_SPACING = {"compact": 0, "standard": 1, "expanded": 2}
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Holds system settings in memory and optionally persists them to a JSON file."""

    def __init__(self, config_file=None):
        self.config_file = config_file
        self._settings = dict(DEFAULT_SETTINGS)
        if config_file and os.path.exists(config_file):
            self.load(config_file)

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value

    def get_board_style(self):
        style = self._settings.get("board_style", DEFAULT_SETTINGS["board_style"])
        return style if style in BOARD_STYLES else DEFAULT_SETTINGS["board_style"]

    def set_board_style(self, style):
        """Set the board display style. Returns False if the style is unknown."""
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        return True

    def cycle_board_style(self):
        """Switch to the next display style (compact -> standard -> expanded -> ...)."""
        current = self.get_board_style()
        index = BOARD_STYLES.index(current)
        new_style = BOARD_STYLES[(index + 1) % len(BOARD_STYLES)]
        self._settings["board_style"] = new_style
        return new_style

    def get_extra_spacing(self):
        return STYLE_EXTRA_SPACING[self.get_board_style()]

    def reset_to_default(self):
        self._settings = dict(DEFAULT_SETTINGS)

    def load(self, path=None):
        path = path or self.config_file
        if not path or not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            self._settings = dict(DEFAULT_SETTINGS)
            self._settings.update(data)
            if self._settings.get("board_style") not in BOARD_STYLES:
                self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]
            return True
        return False

    def save(self, path=None):
        path = path or self.config_file
        if not path:
            return False
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True
