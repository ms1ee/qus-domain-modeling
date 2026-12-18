"""Configuration management for the maze project."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, Optional

DEFAULT_CONFIG: Dict[str, Any] = {
    "generation": {
        "default_algorithm": "dfs",
        "default_size": [10, 10],
        "default_start_point": [0, 0],
    },
    "solving": {
        "algorithms": ["dfs", "bfs", "astar"],
    },
    "data": {
        "default_save_format": "npy",
        "maze_extension": ".npy",
        "metadata_extension": ".json",
    },
    "performance": {
        "default_iterations": 3,
    },
    "complexity": {
        "weights": {"size": 1.0, "path": 1.0, "branch": 0.5, "dead_end": 0.5},
        "difficulty_thresholds": {"easy": 10.0, "medium": 30.0},
    },
}

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")
ALGORITHMS = SOLVING_ALGORITHMS
DEFAULT_ITERATIONS = DEFAULT_CONFIG["performance"]["default_iterations"]
DEFAULT_SAVE_FORMAT = DEFAULT_CONFIG["data"]["default_save_format"]
MAZE_EXTENSION = DEFAULT_CONFIG["data"]["maze_extension"]
METADATA_EXTENSION = DEFAULT_CONFIG["data"]["metadata_extension"]
COMPLEXITY_WEIGHTS: Dict[str, float] = dict(DEFAULT_CONFIG["complexity"]["weights"])
DIFFICULTY_THRESHOLDS: Dict[str, float] = dict(DEFAULT_CONFIG["complexity"]["difficulty_thresholds"])


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


class Config:
    """Configuration holder that merges user settings over the defaults."""

    def __init__(self, settings: Optional[Dict[str, Any]] = None) -> None:
        if settings is not None and not isinstance(settings, dict):
            raise TypeError("settings must be a dictionary")
        self.settings: Dict[str, Any] = _deep_merge(DEFAULT_CONFIG, settings or {})

    def get(self, dotted_key: str, default: Any = None) -> Any:
        """Return a value addressed by a dotted key such as ``'performance.default_iterations'``."""
        node: Any = self.settings
        for part in dotted_key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    @classmethod
    def from_json(cls, path: str) -> "Config":
        """Load configuration overrides from a JSON file."""
        file_path = Path(path)
        if not file_path.exists():
            raise FileNotFoundError(f"configuration file not found: {file_path}")
        with file_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(data)
