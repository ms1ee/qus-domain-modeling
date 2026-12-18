"""Configuration and persistent settings management."""
import json
import os
import time

VALID_BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Stores system settings in a JSON file and provides the operation log."""

    def __init__(self, data_dir=None):
        if data_dir is None:
            root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            data_dir = os.path.join(root, "data")
        self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)
        self.settings_path = os.path.join(self.data_dir, "settings.json")
        self.log_path = os.path.join(self.data_dir, "operation.log")
        self.db_path = os.path.join(self.data_dir, "battle.db")
        self.settings = self._load()

    def _load(self):
        settings = dict(DEFAULT_SETTINGS)
        try:
            with open(self.settings_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                settings.update(data)
        except (OSError, ValueError):
            pass
        if settings.get("board_style") not in VALID_BOARD_STYLES:
            settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        return settings

    def save(self):
        try:
            with open(self.settings_path, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save()

    def get_board_style(self):
        return self.settings.get("board_style", DEFAULT_SETTINGS["board_style"])

    def set_board_style(self, style):
        if style not in VALID_BOARD_STYLES:
            return False
        self.set("board_style", style)
        return True

    def append_log(self, message):
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n"
        try:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass

    def reset(self):
        """Restore default settings and remove the operation log."""
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
        try:
            if os.path.exists(self.log_path):
                os.remove(self.log_path)
        except OSError:
            pass
