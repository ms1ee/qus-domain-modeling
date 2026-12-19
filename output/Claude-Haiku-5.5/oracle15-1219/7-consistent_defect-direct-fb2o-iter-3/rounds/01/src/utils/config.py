"""Persistent system configuration and operation log helpers."""
import json
import os
import time

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_records.db")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
OPERATION_LOG_PATH = os.path.join(DATA_DIR, "operation.log")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {
    "board_style": "standard",
    "last_exit_clean": True,
    "active_game_id": None,
}


class ConfigManager:
    """Stores system settings and system state in a JSON file."""

    def __init__(self, config_path=CONFIG_PATH, log_path=OPERATION_LOG_PATH):
        self.config_path = config_path
        self.log_path = log_path
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk, keeping defaults for missing or broken data."""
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
                    self.settings[key] = data[key]

    def save(self):
        """Write settings to disk."""
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save()

    def update(self, values):
        self.settings.update(values)
        self.save()

    def get_board_style(self):
        style = self.settings.get("board_style")
        return style if style in BOARD_STYLES else "standard"

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            raise ValueError(f"Unknown board style: {style}")
        self.set("board_style", style)

    def reset(self):
        """Restore default settings."""
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()

    def append_operation_log(self, message):
        """Append one line to the operation log file."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.log_path)), exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as handle:
                handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{message}\n")
        except OSError:
            pass

    def clear_operation_log(self):
        try:
            if os.path.exists(self.log_path):
                os.remove(self.log_path)
        except OSError:
            pass
