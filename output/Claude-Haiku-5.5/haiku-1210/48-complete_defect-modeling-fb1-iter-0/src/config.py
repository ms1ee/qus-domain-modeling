"""Configuration management for the maze project.

Settings can be loaded from a JSON file. Missing or unreadable files fall
back to the built-in defaults and record the problem in ``load_error``.
"""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_size": [21, 21],
    "default_algorithm": "dfs",
    "default_seed": None,
    "benchmark_iterations": 3,
    "save_directory": os.path.join("data", "mazes"),
}


class Configuration:
    """Holds project settings and the file they were read from."""

    def __init__(self, settings: Optional[Dict[str, Any]] = None, source_file: str = "") -> None:
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        if settings:
            self.settings.update(settings)
        self.source_file: str = source_file
        self.load_error: Optional[str] = None

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value, or ``default`` if the key is missing."""
        return self.settings.get(key, default)

    @classmethod
    def load(cls, path: Optional[str] = None) -> "Configuration":
        """Load configuration from a JSON file.

        Args:
            path: Path to a JSON object file. ``None`` returns the defaults.

        Returns:
            A Configuration instance. Errors are recorded in ``load_error``
            and never raised.
        """
        if path is None:
            return cls()
        config = cls(source_file=str(path))
        try:
            if not os.path.isfile(path):
                config.load_error = f"configuration file not found: {path}"
                return config
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                config.load_error = "configuration file must contain a JSON object"
                return config
            config.settings.update(data)
        except (OSError, ValueError) as exc:
            config.load_error = f"failed to read configuration: {exc}"
        return config


def get_default_configuration() -> Configuration:
    """Return a Configuration populated with default settings."""
    return Configuration()
