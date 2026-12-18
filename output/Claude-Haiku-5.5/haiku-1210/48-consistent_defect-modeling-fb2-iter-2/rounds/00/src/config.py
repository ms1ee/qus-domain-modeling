"""Configuration management for the maze project."""
from __future__ import annotations

import copy
import json
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "generation": {
        "dfs_default_start": [0, 0],
        "prim_default_start": [1, 1],
    },
    "search": {
        "algorithms": ["dfs", "bfs", "astar"],
    },
    "benchmark": {
        "iterations": 3,
    },
    "complexity": {
        "medium_threshold": 15.0,
        "hard_threshold": 30.0,
    },
}


class Config:
    """Holds project settings with dotted-key access and JSON loading."""

    def __init__(self, overrides: Optional[Dict[str, Any]] = None) -> None:
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        if overrides:
            self.update(overrides)

    def update(self, overrides: Dict[str, Any]) -> None:
        """Deep-merge the given overrides into the current settings."""
        if not isinstance(overrides, dict):
            raise ValueError("overrides must be a dictionary")
        self._merge(self.settings, overrides)

    def get(self, dotted_key: str, default: Any = None) -> Any:
        """Return a setting using a dotted key such as 'benchmark.iterations'."""
        node: Any = self.settings
        for part in dotted_key.split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                return default
        return node

    @classmethod
    def from_json(cls, path: str) -> "Config":
        """Create a configuration from a JSON file; raises ValueError on failure."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot load configuration from {path!r}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(data)

    @staticmethod
    def _merge(base: Dict[str, Any], extra: Dict[str, Any]) -> None:
        for key, value in extra.items():
            if isinstance(value, dict) and isinstance(base.get(key), dict):
                Config._merge(base[key], value)
            else:
                base[key] = copy.deepcopy(value)
