"""Configuration management backed by an optional JSON file."""

import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "data_directory": "data",
    "default_start_point": [0, 0],
    "default_iterations": 3,
    "random_seed": None,
}

DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "config.json"
)


class Config:
    """Holds runtime settings and optionally reads/writes them as JSON."""

    def __init__(self, config_file_path: Optional[str] = None) -> None:
        self.config_file_path: str = config_file_path or DEFAULT_CONFIG_PATH
        self.settings: Dict[str, Any] = {
            key: (list(value) if isinstance(value, list) else value)
            for key, value in DEFAULT_SETTINGS.items()
        }
        if os.path.isfile(self.config_file_path):
            self.load()

    def load(self) -> bool:
        """Load settings from the JSON file, keeping defaults on failure."""
        try:
            with open(self.config_file_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return False
        if not isinstance(data, dict):
            return False
        self.settings.update(data)
        return True

    def save(self) -> bool:
        """Write current settings to the JSON file."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_file_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_file_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError:
            return False
        return True

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value or the default."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a setting value."""
        self.settings[key] = value
