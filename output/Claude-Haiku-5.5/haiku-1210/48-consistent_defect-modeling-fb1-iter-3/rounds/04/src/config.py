"""Configuration management for the maze project."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from typing import List, Optional


@dataclass
class Config:
    """Default settings used across the maze system."""

    default_size: int = 21
    default_dfs_start_point: List[int] = field(default_factory=lambda: [0, 0])
    default_prim_start_point: List[int] = field(default_factory=lambda: [1, 1])
    default_iterations: int = 3
    default_algorithms: List[str] = field(default_factory=lambda: ["dfs", "bfs", "astar"])
    default_seed: Optional[int] = None

    def to_dict(self) -> dict:
        """Return the configuration as a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Config":
        """Build a configuration from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        values = {key: value for key, value in data.items() if key in known}
        return cls(**values)


def load_config(path: Optional[str] = None) -> Config:
    """Load configuration from a JSON file, or return defaults when path is None."""
    if path is None:
        return Config()
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Configuration file not found: {path}")
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Configuration file must contain a JSON object")
    return Config.from_dict(data)


DEFAULT_CONFIG = Config()
