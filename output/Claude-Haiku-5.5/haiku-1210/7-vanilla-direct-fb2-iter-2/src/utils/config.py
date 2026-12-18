"""System configuration persistence."""
import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_CONFIG = {"board_style": "standard"}


def _default_config_path():
    utils_dir = os.path.dirname(os.path.abspath(__file__))
    src_dir = os.path.dirname(utils_dir)
    root_dir = os.path.dirname(src_dir)
    return os.path.join(root_dir, "data", "config.json")


class ConfigManager:
    """Stores system settings such as board display style in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or _default_config_path()
        self.settings = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    self.settings.update(data)
            except (OSError, ValueError):
                self.settings = dict(DEFAULT_CONFIG)
        if self.settings.get("board_style") not in BOARD_STYLES:
            self.settings["board_style"] = DEFAULT_CONFIG["board_style"]

    def save(self):
        folder = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(folder, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self.settings, fh, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save()

    @property
    def board_style(self):
        return self.settings.get("board_style", DEFAULT_CONFIG["board_style"])

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.set("board_style", style)
        return True

    def reset(self):
        self.settings = dict(DEFAULT_CONFIG)
        self.save()
