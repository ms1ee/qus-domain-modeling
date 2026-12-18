"""Configuration management for the maze system.

Settings are stored as nested dictionaries and can be loaded from or saved to
JSON configuration files.
"""

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Dict[str, Any]] = {
    "generation": {
        "default_algorithm": "dfs",
        "default_size": [21, 21],
        "default_start_point": [0, 0],
        "seed": None,
    },
    "solving": {
        "default_algorithm": "astar",
        "algorithms": ["dfs", "bfs", "astar"],
    },
    "performance": {
        "iterations": 3,
    },
    "data": {
        "default_save_path": "data/mazes",
    },
}


def _deep_update(target: Dict[str, Any], updates: Dict[str, Any]) -> None:
    """Recursively merge ``updates`` into ``target`` in place."""
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_update(target[key], value)
        else:
            target[key] = copy.deepcopy(value)


class Config:
    """Holds configuration settings for the maze system."""

    def __init__(self, settings: Optional[Dict[str, Any]] = None, source_file: str = ""):
        self.settings: Dict[str, Dict[str, Any]] = copy.deepcopy(DEFAULT_SETTINGS)
        if settings:
            if not isinstance(settings, dict):
                raise TypeError("settings must be a dictionary")
            _deep_update(self.settings, settings)
        self.source_file = source_file

    @classmethod
    def from_file(cls, path: str) -> "Config":
        """Load configuration from a JSON file.

        Raises:
            FileNotFoundError: if the file does not exist.
            ValueError: if the file is not valid JSON or not a JSON object.
        """
        if not isinstance(path, str) or not path.strip():
            raise ValueError("config path must be a non-empty string")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"configuration file not found: {path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"configuration file is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(settings=data, source_file=path)

    def get(self, section: str, key: Optional[str] = None, default: Any = None) -> Any:
        """Return a section (when key is None) or a single setting."""
        if section not in self.settings:
            return default
        section_data = self.settings[section]
        if key is None:
            return copy.deepcopy(section_data)
        return copy.deepcopy(section_data.get(key, default))

    def set(self, section: str, key: str, value: Any) -> None:
        """Set a single setting value."""
        if not isinstance(section, str) or not isinstance(key, str):
            raise TypeError("section and key must be strings")
        self.settings.setdefault(section, {})[key] = copy.deepcopy(value)

    def save(self, path: Optional[str] = None) -> str:
        """Write the settings to a JSON file and return the path used."""
        target = path or self.source_file
        if not target:
            raise ValueError("no path provided for saving configuration")
        directory = os.path.dirname(os.path.abspath(target))
        os.makedirs(directory, exist_ok=True)
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, indent=2)
        return target


def load_config(path: Optional[str] = None) -> Config:
    """Return a Config loaded from ``path``, or the defaults when path is None."""
    if path is None:
        return Config()
    return Config.from_file(path)
