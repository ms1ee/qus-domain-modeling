"""System configuration storage (board display style and other preferences)."""
import json
import os

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(BASE_DIR, "data")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Stores user preferences. Construction performs no file I/O; call load() explicitly."""

    def __init__(self, config_path=DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self.settings = dict(DEFAULT_SETTINGS)

    def load(self):
        """Load settings from the JSON file. Returns True if the file was read successfully."""
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self.settings["board_style"] = style
        return True

    def save(self):
        """Persist settings to the JSON file. Returns True on success."""
        try:
            folder = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(folder, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self.settings, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get_board_style(self):
        return self.settings.get("board_style", "standard")

    def set_board_style(self, style):
        """Switch board style (compact/standard/expanded). Returns False for unknown styles."""
        normalized = str(style).strip().lower()
        if normalized not in BOARD_STYLES:
            return False
        self.settings["board_style"] = normalized
        self.save()
        return True

    def reset(self):
        """Revert all settings to defaults."""
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
