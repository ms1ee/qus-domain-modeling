"""System configuration management."""
import json
import os

VALID_BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_CONFIG = {
    "board_style": "standard",
}


class ConfigManager:
    """Stores display and system settings.

    Settings live in memory and are optionally persisted to a JSON file
    when a path is supplied. Constructing the manager never writes files.
    """

    def __init__(self, config_path=None):
        self.config_path = config_path
        self._config = dict(DEFAULT_CONFIG)
        if config_path and os.path.exists(config_path):
            self.load()

    def load(self):
        """Load settings from the JSON file if it exists and is valid."""
        if not self.config_path:
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        for key in DEFAULT_CONFIG:
            if key in data:
                self._config[key] = data[key]
        if self._config.get("board_style") not in VALID_BOARD_STYLES:
            self._config["board_style"] = DEFAULT_CONFIG["board_style"]
        return True

    def save(self):
        """Persist settings to the JSON file when a path is configured."""
        if not self.config_path:
            return False
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        try:
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._config, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        """Return a configuration value."""
        if key in self._config:
            return self._config[key]
        return DEFAULT_CONFIG.get(key, default)

    def set(self, key, value):
        """Set a configuration value."""
        self._config[key] = value

    def get_board_style(self):
        """Return the current board display style."""
        return self.get("board_style", DEFAULT_CONFIG["board_style"])

    def set_board_style(self, style):
        """Set the board display style. Returns False for invalid styles."""
        if style not in VALID_BOARD_STYLES:
            return False
        self._config["board_style"] = style
        return True

    def reset_to_default(self):
        """Restore every setting to its default value."""
        self._config = dict(DEFAULT_CONFIG)
