"""System configuration management (board display style, profile limits, lobby state)."""
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "system_config.json")
BOARD_DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_MAX_PLAYER_PROFILES = 10

_DEFAULTS = {
    "board_display_style": "standard",
    "max_player_profiles": DEFAULT_MAX_PLAYER_PROFILES,
    "last_exit_state": "",
}


class ConfigManager:
    """Stores system settings in a small JSON file and restores defaults on demand."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = dict(_DEFAULTS)
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                stored = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(stored, dict):
            for key in _DEFAULTS:
                if key in stored:
                    self._data[key] = stored[key]
        if self._data.get("board_display_style") not in BOARD_DISPLAY_STYLES:
            self._data["board_display_style"] = _DEFAULTS["board_display_style"]

    def save(self):
        """Persist settings to disk. Returns False if the file cannot be written."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value
        return self.save()

    @property
    def board_display_style(self):
        return self._data["board_display_style"]

    def set_board_display_style(self, style):
        if style not in BOARD_DISPLAY_STYLES:
            return False
        return self.set("board_display_style", style)

    @property
    def max_player_profiles(self):
        return int(self._data.get("max_player_profiles", DEFAULT_MAX_PLAYER_PROFILES))

    @property
    def last_exit_state(self):
        return self._data.get("last_exit_state", "")

    def set_last_exit_state(self, state):
        return self.set("last_exit_state", state)

    def reset_to_defaults(self):
        self._data = dict(_DEFAULTS)
        return self.save()
