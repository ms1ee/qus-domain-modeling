"""Configuration management for the maze project (JSON-backed settings)."""

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_size": 21,
    "default_start_point": [0, 0],
    "default_algorithm": "dfs",
    "default_iterations": 5,
    "wall_removal_count": 0,
    "data_directory": "data",
}

DEFAULT_CONFIG_FILE = "config.json"


class Config:
    """Holds project settings and reads/writes them as JSON."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        self.config_path: str = config_path if config_path else DEFAULT_CONFIG_FILE
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.last_error: Optional[str] = None
        if os.path.isfile(self.config_path):
            self.load()

    def load(self, path: Optional[str] = None) -> bool:
        """Load settings from a JSON file. Returns True on success."""
        target = path if path else self.config_path
        try:
            with open(target, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                raise ValueError("configuration file must contain a JSON object")
            self.settings.update(data)
            self.last_error = None
            return True
        except (OSError, ValueError) as exc:
            self.last_error = f"failed to load configuration: {exc}"
            return False

    def save(self, path: Optional[str] = None) -> bool:
        """Save settings to a JSON file. Returns True on success."""
        target = path if path else self.config_path
        try:
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
            self.last_error = None
            return True
        except (OSError, TypeError, ValueError) as exc:
            self.last_error = f"failed to save configuration: {exc}"
            return False

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value or the default."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a setting value."""
        self.settings[key] = value
