"""Persistent configuration management."""
import json
import os

from utils.display import BOARD_STYLES

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORAGE_DIR = os.path.join(PROJECT_ROOT, "storage")
CONFIG_FILE = os.path.join(STORAGE_DIR, "config.json")
DB_FILE = os.path.join(STORAGE_DIR, "battle_data.db")
EXPORT_DIR = os.path.join(STORAGE_DIR, "exports")

DEFAULT_CONFIG = {
    "board_style": "standard",
    "batch_size": 5,
}


class ConfigManager:
    """Stores user configuration (board display style, log batch size) as JSON."""

    def __init__(self):
        self._data = dict(DEFAULT_CONFIG)
        self._load()

    def _load(self):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                for key in DEFAULT_CONFIG:
                    if key in loaded:
                        self._data[key] = loaded[key]
        except (OSError, ValueError):
            self._data = dict(DEFAULT_CONFIG)

    def _save(self):
        try:
            os.makedirs(STORAGE_DIR, exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value
        self._save()

    def get_board_style(self):
        style = self._data.get("board_style", DEFAULT_CONFIG["board_style"])
        return style if style in BOARD_STYLES else DEFAULT_CONFIG["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            raise ValueError(f"unsupported board style: {style}")
        self.set("board_style", style)

    def get_batch_size(self):
        try:
            return max(1, int(self._data.get("batch_size", DEFAULT_CONFIG["batch_size"])))
        except (TypeError, ValueError):
            return DEFAULT_CONFIG["batch_size"]

    def reset(self):
        self._data = dict(DEFAULT_CONFIG)
        self._save()

    def get_db_path(self):
        return DB_FILE

    def get_export_dir(self):
        return EXPORT_DIR
