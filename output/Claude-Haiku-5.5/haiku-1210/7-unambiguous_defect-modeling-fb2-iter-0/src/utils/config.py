"""System configuration persisted to a JSON file."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {
    "display_style": "standard",
    "allow_data_reset": True,
}


class ConfigManager:
    def __init__(self, config_path=None):
        self.config_path = config_path or os.path.join(os.getcwd(), "battle_config.json")
        self._settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        display_style = data.get("display_style")
        if display_style in DISPLAY_STYLES:
            self._settings["display_style"] = display_style
        if isinstance(data.get("allow_data_reset"), bool):
            self._settings["allow_data_reset"] = data["allow_data_reset"]
        return True

    def save(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get_display_style(self):
        return self._settings["display_style"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._settings["display_style"] = style
        return self.save()

    def cycle_display_style(self):
        current = self.get_display_style()
        index = DISPLAY_STYLES.index(current)
        new_style = DISPLAY_STYLES[(index + 1) % len(DISPLAY_STYLES)]
        self.set_display_style(new_style)
        return new_style

    def is_data_reset_allowed(self):
        return bool(self._settings["allow_data_reset"])

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        return self.save()
