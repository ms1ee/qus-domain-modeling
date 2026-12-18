"""System configuration, persistent settings and operation logging."""

import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard", "clean_exit": True}


def _project_root():
    here = os.path.dirname(os.path.abspath(__file__))  # src/utils
    return os.path.dirname(os.path.dirname(here))       # project root


class ConfigManager:
    """Loads and stores system settings in a JSON file under the runtime directory."""

    def __init__(self, runtime_dir=None):
        self.runtime_dir = runtime_dir or os.path.join(_project_root(), "runtime")
        os.makedirs(self.runtime_dir, exist_ok=True)
        self.config_path = os.path.join(self.runtime_dir, "config.json")
        self.log_path = os.path.join(self.runtime_dir, "operations.log")
        self._settings = dict(DEFAULT_SETTINGS)
        self._load()

    @property
    def database_path(self):
        return os.path.join(self.runtime_dir, "game_data.db")

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self._settings.update(data)
        except (OSError, ValueError):
            pass
        if self._settings.get("board_style") not in BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]

    def _save(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        self._save()

    def get_board_style(self):
        style = self._settings.get("board_style")
        return style if style in BOARD_STYLES else "standard"

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        self._save()
        return True

    def reset_settings(self):
        """Restore default settings. The clean-exit flag is preserved."""
        keep_clean = self._settings.get("clean_exit", True)
        self._settings = dict(DEFAULT_SETTINGS)
        self._settings["clean_exit"] = keep_clean
        self._save()

    def append_operation_log(self, text):
        try:
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except OSError:
            pass

    def clear_operation_log(self):
        try:
            if os.path.exists(self.log_path):
                os.remove(self.log_path)
        except OSError:
            pass
