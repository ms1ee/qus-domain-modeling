"""Configuration management for the maze project."""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "generation": {
        "default_dfs_start": [0, 0],
        "default_prim_start": [1, 1],
        "min_size": 3,
        "default_wall_removal": 0,
    },
    "solving": {
        "algorithms": ["dfs", "bfs", "astar"],
    },
    "performance": {
        "iterations": 5,
    },
    "storage": {
        "save_directory": "output",
        "format": "json",
    },
}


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
    """Holds project settings and supports dotted-key access."""

    def __init__(self, settings: Optional[Dict[str, Any]] = None) -> None:
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        if settings:
            self.settings = _deep_merge(self.settings, settings)

    def get(self, dotted_key: str, default: Any = None) -> Any:
        """Return a setting such as ``"generation.min_size"``."""
        node: Any = self.settings
        for part in dotted_key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, dotted_key: str, value: Any) -> None:
        """Set a setting, creating intermediate sections when needed."""
        parts = dotted_key.split(".")
        node = self.settings
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value

    def load_json(self, path: str) -> Dict[str, Any]:
        """Merge settings from a JSON file. Returns a status dictionary."""
        if not os.path.isfile(path):
            return {"success": False, "error": f"config file not found: {path}"}
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {"success": False, "error": f"cannot read config file: {exc}"}
        if not isinstance(payload, dict):
            return {"success": False, "error": "config file must contain a JSON object"}
        self.settings = _deep_merge(self.settings, payload)
        return {"success": True, "error": None}

    def save_json(self, path: str) -> Dict[str, Any]:
        """Write current settings to a JSON file. Returns a status dictionary."""
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError as exc:
            return {"success": False, "error": f"cannot write config file: {exc}"}
        return {"success": True, "error": None, "file_size": os.path.getsize(path)}
