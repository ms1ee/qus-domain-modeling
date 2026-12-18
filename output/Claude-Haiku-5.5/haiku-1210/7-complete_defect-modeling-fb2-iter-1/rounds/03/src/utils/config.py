"""System configuration persistence: display style, unfinished battle, exit state."""

import json
import os
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_STORAGE_DIR = os.path.join(PROJECT_ROOT, "storage")
DEFAULT_DB_PATH = os.path.join(DEFAULT_STORAGE_DIR, "battle_data.db")
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_STORAGE_DIR, "system_config.json")
DEFAULT_ANALYSIS_REPORT_PATH = os.path.join(DEFAULT_STORAGE_DIR, "analysis_report.csv")
DISPLAY_STYLES = ("compact", "standard", "expanded")

_DEFAULTS = {
    "display_style": "standard",
    "last_exit_time": None,
    "unfinished_game_id": None,
}


class ConfigManager:
    """Stores system settings in a small JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = dict(_DEFAULTS)
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
        except (OSError, ValueError):
            return
        if isinstance(loaded, dict):
            for key in _DEFAULTS:
                if key in loaded:
                    self._data[key] = loaded[key]
        if self._data.get("display_style") not in DISPLAY_STYLES:
            self._data["display_style"] = "standard"

    def _save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        tmp_path = self.config_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(self._data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.config_path)

    # Display style -------------------------------------------------------
    def get_display_style(self):
        return self._data.get("display_style", "standard")

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._data["display_style"] = style
        self._save()
        return True

    # Unfinished battle ---------------------------------------------------
    def get_unfinished_game_id(self):
        return self._data.get("unfinished_game_id")

    def set_unfinished_game_id(self, game_id):
        self._data["unfinished_game_id"] = game_id
        self._save()

    # Exit state ----------------------------------------------------------
    def get_last_exit_time(self):
        return self._data.get("last_exit_time")

    def record_exit(self):
        self._data["last_exit_time"] = time.time()
        self._save()

    def reset_to_defaults(self):
        self._data = dict(_DEFAULTS)
        self._save()
