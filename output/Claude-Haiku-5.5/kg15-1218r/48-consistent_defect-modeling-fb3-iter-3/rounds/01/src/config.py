"""Configuration management for the maze project."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional, Sequence

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "maze_config.json")

DEFAULT_SIZE = (15, 15)
DEFAULT_START_POINTS = {"dfs": [0, 0], "prim": [1, 1]}
DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")


class Config:
    """Holds default generation settings and loads/saves them as JSON."""

    def __init__(
        self,
        default_size: Sequence[int] = DEFAULT_SIZE,
        default_start_point: Optional[Sequence[int]] = None,
        config_path: Optional[str] = None,
    ) -> None:
        self.default_size = tuple(int(v) for v in default_size)
        self.default_start_point = (
            [int(v) for v in default_start_point]
            if default_start_point is not None
            else [0, 0]
        )
        self.config_path = config_path or DEFAULT_CONFIG_PATH

    def as_dict(self) -> Dict[str, Any]:
        """Return the configuration as a plain dictionary."""
        return {
            "default_size": list(self.default_size),
            "default_start_point": list(self.default_start_point),
        }

    def load(self) -> bool:
        """Load settings from ``config_path``. Returns True on success."""
        if not os.path.isfile(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            size = data.get("default_size", list(self.default_size))
            start = data.get("default_start_point", self.default_start_point)
            if len(size) != 2 or len(start) != 2:
                return False
            self.default_size = (int(size[0]), int(size[1]))
            self.default_start_point = [int(start[0]), int(start[1])]
            return True
        except (OSError, ValueError, TypeError, AttributeError):
            return False

    def save(self) -> str:
        """Write settings to ``config_path`` and return the path."""
        directory = os.path.dirname(self.config_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self.as_dict(), handle, indent=2)
        return self.config_path
