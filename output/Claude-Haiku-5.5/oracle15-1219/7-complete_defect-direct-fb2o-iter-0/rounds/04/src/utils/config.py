"""System configuration: paths, board display style and persistence."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "battle.db")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
ANALYSIS_EXPORT_PATH = os.path.join(DATA_DIR, "analysis_export.csv")

STYLES = ("compact", "standard", "expanded")
DEFAULT_STYLE = "standard"


class ConfigManager:
    """Holds system settings such as the board display style."""

    def __init__(self):
        self.config_path = CONFIG_PATH
        self.board_style = DEFAULT_STYLE
        self.load()

    def load(self):
        """Load settings from the configuration file. Returns True when loaded."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_style")
        if style in STYLES:
            self.board_style = style
            return True
        return False

    def save(self):
        """Persist settings to the configuration file."""
        directory = os.path.dirname(self.config_path)
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump({"board_style": self.board_style}, handle,
                      ensure_ascii=False, indent=2)

    def get_style(self):
        return self.board_style

    def set_style(self, style):
        """Set the board style. Returns False for unknown styles."""
        if style not in STYLES:
            return False
        self.board_style = style
        return True

    def reset(self):
        """Restore default settings."""
        self.board_style = DEFAULT_STYLE
