"""System configuration: display style and default-state handling."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "system_config.json")
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "battle_system.db")
DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"


class ConfigManager:
    """Holds system settings and persists them as a small JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.config_id = "default"
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.default_state_restored = False
        self.load()

    def load(self):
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
        self.default_state_restored = bool(data.get("default_state_restored", False))
        return True

    def save(self):
        data = {
            "config_id": self.config_id,
            "display_style": self.display_style,
            "default_state_restored": self.default_state_restored,
        }
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        return True

    def reset_to_defaults(self):
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.default_state_restored = True
