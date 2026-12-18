"""Configuration management for the maze project."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict, List


@dataclass
class Config:
    """Project-wide default settings.

    Matrix convention: 0 is a passage, 1 is a wall.
    Coordinates are always [row, column].
    """

    default_size: int = 21
    default_start_point: List[int] = field(default_factory=lambda: [1, 1])
    dfs_default_start_point: List[int] = field(default_factory=lambda: [0, 0])
    prim_default_start_point: List[int] = field(default_factory=lambda: [1, 1])
    iterations: int = 5
    comparison_algorithms: List[str] = field(
        default_factory=lambda: ["dfs", "bfs", "astar"]
    )

    def to_dict(self) -> Dict[str, Any]:
        """Return the configuration as a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Config":
        """Build a configuration from a dictionary, ignoring unknown keys."""
        if not isinstance(data, dict):
            raise ValueError("configuration must be a JSON object")
        known = {item.name for item in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in known})

    @classmethod
    def load(cls, path: str) -> "Config":
        """Load a configuration from a JSON file.

        Raises:
            ValueError: if the file cannot be read or parsed.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except OSError as exc:
            raise ValueError(f"cannot read configuration file '{path}': {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in configuration file '{path}': {exc}") from exc
        return cls.from_dict(data)


DEFAULT_CONFIG = Config()
