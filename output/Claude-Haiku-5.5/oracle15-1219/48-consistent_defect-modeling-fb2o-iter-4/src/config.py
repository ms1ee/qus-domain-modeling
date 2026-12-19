"""Configuration management for the maze project."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional


def _as_point(value: Any) -> List[int]:
    """Convert a configuration value into a [row, column] integer list."""
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"Configuration point must be a [row, column] pair, got {value!r}.")
    row, col = value
    if isinstance(row, bool) or isinstance(col, bool):
        raise ValueError("Configuration point coordinates must be integers.")
    if not isinstance(row, int) or not isinstance(col, int):
        raise ValueError("Configuration point coordinates must be integers.")
    return [row, col]


class Config:
    """Holds default start points and tunable settings for the project."""

    def __init__(self, settings: Optional[Dict[str, Any]] = None) -> None:
        self.default_start_dfs: List[int] = [0, 0]
        self.default_start_prim: List[int] = [1, 1]
        self.settings: Dict[str, Any] = {
            "default_size": 21,
            "min_size": 3,
            "max_size": 2001,
            "default_iterations": 5,
            "difficulty_thresholds": {"easy": 10.0, "medium": 20.0, "hard": 30.0},
        }
        if settings:
            self.update(settings)

    def update(self, overrides: Dict[str, Any]) -> None:
        """Apply configuration overrides."""
        for key, value in overrides.items():
            if key == "default_start_dfs":
                self.default_start_dfs = _as_point(value)
            elif key == "default_start_prim":
                self.default_start_prim = _as_point(value)
            else:
                self.settings[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value or a default."""
        return self.settings.get(key, default)

    @classmethod
    def from_json(cls, path: str) -> "Config":
        """Load configuration from a JSON file."""
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("Configuration JSON must contain an object.")
        return cls(data)

    def to_json(self, path: str) -> None:
        """Write the configuration to a JSON file."""
        payload = {
            "default_start_dfs": self.default_start_dfs,
            "default_start_prim": self.default_start_prim,
            **self.settings,
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
