"""System configuration and persisted application state."""

import json
import os

_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DATA_DIR = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_records.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "system_config.json")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"


def _default_state():
    return {"board_style": DEFAULT_BOARD_STYLE, "last_exit_clean": True}


class ConfigManager:
    """Holds board display style and small persisted system state."""

    def __init__(self):
        self.config_path = DEFAULT_CONFIG_PATH
        self._data = _default_state()
        self._load()

    def _load(self):
        if not os.path.isfile(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
        except (OSError, ValueError):
            return
        if isinstance(loaded, dict):
            self._data.update(loaded)
        if self._data.get("board_style") not in BOARD_STYLES:
            self._data["board_style"] = DEFAULT_BOARD_STYLE

    def save(self):
        os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self._data, fh, ensure_ascii=False, indent=2)

    def get_board_style(self):
        return self._data.get("board_style", DEFAULT_BOARD_STYLE)

    def set_board_style(self, style):
        if not isinstance(style, str) or style.lower() not in BOARD_STYLES:
            return False
        self._data["board_style"] = style.lower()
        self.save()
        return True

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value
        self.save()

    def reset(self):
        self._data = _default_state()
        self.save()
