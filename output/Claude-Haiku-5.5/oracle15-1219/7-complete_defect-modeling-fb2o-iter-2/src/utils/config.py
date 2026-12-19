"""System configuration persistence (board display style, last exit state)."""
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORAGE_DIR = os.path.join(PROJECT_ROOT, "storage")
DEFAULT_DB_PATH = os.path.join(STORAGE_DIR, "battle_records.db")
DEFAULT_CONFIG_PATH = os.path.join(STORAGE_DIR, "system_config.json")

VALID_DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"


class ConfigManager:
    """Stores system settings such as board display style and unfinished-battle state."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._state = self._default_state()
        self._load()

    @staticmethod
    def _default_state():
        return {"display_style": DEFAULT_DISPLAY_STYLE, "last_exit_state": ""}

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("display_style")
        if style in VALID_DISPLAY_STYLES:
            self._state["display_style"] = style
        last_state = data.get("last_exit_state")
        if isinstance(last_state, str):
            self._state["last_exit_state"] = last_state

    def save(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._state, handle, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get_display_style(self):
        return self._state["display_style"]

    def set_display_style(self, style):
        if style not in VALID_DISPLAY_STYLES:
            return False
        self._state["display_style"] = style
        self.save()
        return True

    def get_last_exit_state(self):
        return self._state["last_exit_state"]

    def set_last_exit_state(self, state):
        self._state["last_exit_state"] = state or ""
        self.save()

    def reset(self):
        self._state = self._default_state()
        self.save()
