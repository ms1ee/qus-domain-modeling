"""System configuration management (board display style and other settings)."""
import json
import os

VALID_BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard"}


def default_config_path():
    """Return the default location of the configuration file (<project>/data/config.json)."""
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(project_root, "data", "config.json")


class ConfigManager:
    """Loads, stores and saves system settings."""

    def __init__(self, config_path=None):
        self.config_path = config_path or default_config_path()
        self._settings = dict(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings.get("board_style") not in VALID_BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self._settings, handle, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        try:
            self.save()
        except OSError:
            pass

    def get_board_style(self):
        return self._settings.get("board_style", DEFAULT_SETTINGS["board_style"])

    def set_board_style(self, style):
        """Set the board style. Returns False if the style is not supported."""
        if style not in VALID_BOARD_STYLES:
            return False
        self.set("board_style", style)
        return True

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        try:
            self.save()
        except OSError:
            pass
