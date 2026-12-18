"""System configuration persistence (board display style and storage paths)."""
import json
import os

DATA_DIR = os.path.join(os.getcwd(), "game_data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battles.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
EXPORT_DIR = os.path.join(DATA_DIR, "exports")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"


class ConfigManager:
    """Stores user-adjustable settings. Missing or corrupted files fall back to defaults."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.display_style = DEFAULT_DISPLAY_STYLE
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("board_display_style")
        if style in DISPLAY_STYLES:
            self.display_style = style

    def save(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump({"board_display_style": self.display_style},
                          handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get_display_style(self):
        return self.display_style

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        self.save()
        return True

    def cycle_display_style(self):
        index = DISPLAY_STYLES.index(self.display_style)
        self.set_display_style(DISPLAY_STYLES[(index + 1) % len(DISPLAY_STYLES)])
        return self.display_style

    def reset_to_defaults(self):
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.save()
