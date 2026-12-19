"""Configuration management for the maze project (JSON-backed settings)."""
from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_size": [21, 21],
    "default_start_point": [0, 0],
    "random_seed": None,
    "default_algorithms": ["dfs", "bfs", "astar"],
    "default_iterations": 3,
    "wall_removal_default": 0,
    "data_dir": "data",
}


class Config:
    """Holds project settings; optionally loads them from a JSON file."""

    def __init__(self, settings_file: Optional[str] = None) -> None:
        self.settings_file = settings_file
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.last_error: Optional[str] = None
        if settings_file is not None and os.path.exists(settings_file):
            self.load(settings_file)

    def load(self, path: Optional[str] = None) -> bool:
        """Load settings from a JSON file, merging over the defaults.

        Returns True on success; on failure returns False and sets last_error.
        """
        target = path if path is not None else self.settings_file
        if not target:
            self.last_error = "no settings file specified"
            return False
        try:
            with open(target, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            self.last_error = f"failed to read settings file {target!r}: {exc}"
            return False
        if not isinstance(data, dict):
            self.last_error = "settings file must contain a JSON object"
            return False
        self.settings.update(data)
        self.last_error = None
        return True

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value, or default when missing."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a setting value."""
        self.settings[key] = value

    def save(self, path: Optional[str] = None) -> bool:
        """Write current settings to a JSON file."""
        target = path if path is not None else self.settings_file
        if not target:
            self.last_error = "no settings file specified"
            return False
        try:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except (OSError, TypeError) as exc:
            self.last_error = f"failed to write settings file {target!r}: {exc}"
            return False
        self.last_error = None
        return True
