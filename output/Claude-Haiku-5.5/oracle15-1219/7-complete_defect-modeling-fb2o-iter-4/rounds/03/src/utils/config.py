"""System configuration management (display style, clean-exit state, reset time)."""
import json
import os
import time

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(ROOT_DIR, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_data.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "system_config.json")
EXPORT_DIR = os.path.join(DATA_DIR, "exports")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "展开"}


class ConfigManager:
    """Holds and persists system-level settings."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.display_style = "standard"
        self.data_reset_at = None
        self.clean_exit = True
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        style = data.get("display_style", "standard")
        if style in DISPLAY_STYLES:
            self.display_style = style
        self.data_reset_at = data.get("data_reset_at")
        self.clean_exit = bool(data.get("clean_exit", True))

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "display_style": self.display_style,
            "data_reset_at": self.data_reset_at,
            "clean_exit": self.clean_exit,
        }
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        self.save()
        return True

    def mark_running(self):
        """Record that the program is running (an unclean exit would leave this flag set)."""
        self.clean_exit = False
        self.save()

    def mark_clean_exit(self):
        self.clean_exit = True
        self.save()

    def reset_to_default(self):
        """Revert configuration to default state after a manual data clear."""
        self.display_style = "standard"
        self.data_reset_at = int(time.time())
        self.clean_exit = True
        self.save()
