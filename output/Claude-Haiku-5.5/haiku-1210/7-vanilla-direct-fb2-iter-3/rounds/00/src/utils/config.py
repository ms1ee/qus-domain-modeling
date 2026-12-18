"""System configuration persistence (board display style and related settings)."""
import json
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "game_data.db")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    def __init__(self, config_path=CONFIG_PATH):
        self.config_path = config_path
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from file; invalid or missing content falls back to defaults."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self.settings["board_style"] = style

    def save(self):
        """Persist settings to file."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
        except OSError as exc:
            print(f"警告：配置保存失败 ({exc})")

    def get_board_style(self):
        return self.settings.get("board_style", "standard")

    def set_board_style(self, style):
        """Set board display style; returns False if the style is unknown."""
        if style not in BOARD_STYLES:
            return False
        self.settings["board_style"] = style
        self.save()
        return True

    def reset_to_defaults(self):
        """Restore default settings."""
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
