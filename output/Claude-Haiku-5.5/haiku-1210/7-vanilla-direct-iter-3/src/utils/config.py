"""System configuration storage (display style and related settings)."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "config.json")
DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"display_style": "standard"}


class ConfigManager:
    """Loads and stores settings in a JSON file; falls back to defaults."""

    def __init__(self):
        self.path = DEFAULT_CONFIG_PATH
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self.settings[key] = data[key]
        if self.settings.get("display_style") not in DISPLAY_STYLES:
            self.settings["display_style"] = DEFAULT_SETTINGS["display_style"]

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        return self.save()

    def get_display_style(self):
        return self.settings.get("display_style", DEFAULT_SETTINGS["display_style"])

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        return self.set("display_style", style)

    def reset_to_defaults(self):
        self.settings = dict(DEFAULT_SETTINGS)
        return self.save()
