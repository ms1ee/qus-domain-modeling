"""System configuration persistence (board display style and other settings)."""
import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
_DEFAULTS = {"board_style": "standard"}
_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG_PATH = os.path.join(_SRC_DIR, "system_config.json")


class ConfigManager:
    """Stores system settings in a JSON file and provides typed accessors."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = dict(_DEFAULTS)
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                self._data.update(loaded)
        except (OSError, ValueError):
            pass
        if self._data.get("board_style") not in BOARD_STYLES:
            self._data["board_style"] = _DEFAULTS["board_style"]

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._data, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value
        return self.save()

    def get_board_style(self):
        return self._data.get("board_style", _DEFAULTS["board_style"])

    def set_board_style(self, style):
        """Set board style to compact/standard/expanded. Returns False if invalid."""
        if style not in BOARD_STYLES:
            return False
        self._data["board_style"] = style
        return self.save()

    def reset(self):
        """Restore default settings."""
        self._data = dict(_DEFAULTS)
        return self.save()
