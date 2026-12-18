"""System configuration management and shared path constants."""
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
EXPORT_DIR = os.path.join(DATA_DIR, "exports")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Holds user-adjustable settings such as the board display style."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk. Returns True when a valid file was read."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self.settings["board_style"] = style
        return True

    def save(self):
        """Persist the current settings to disk."""
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, ensure_ascii=False, indent=2)

    def get_board_style(self):
        return self.settings.get("board_style", DEFAULT_SETTINGS["board_style"])

    def set_board_style(self, style):
        """Set the board style. Returns False for unknown styles."""
        if style not in BOARD_STYLES:
            return False
        self.settings["board_style"] = style
        return True

    def reset_to_defaults(self):
        self.settings = dict(DEFAULT_SETTINGS)
