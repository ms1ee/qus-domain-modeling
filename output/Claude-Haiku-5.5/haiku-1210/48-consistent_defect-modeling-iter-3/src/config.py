"""Configuration management for the maze project."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from typing import List, Tuple


@dataclass
class Config:
    """Project-wide default settings."""

    default_size: Tuple[int, int] = (21, 21)
    default_start_dfs: List[int] = field(default_factory=lambda: [0, 0])
    default_start_prim: List[int] = field(default_factory=lambda: [1, 1])
    default_iterations: int = 5
    data_dir: str = "data"
    # (maximum complexity score, label) pairs checked in order.
    complexity_thresholds: List[Tuple[float, str]] = field(
        default_factory=lambda: [(12.0, "Easy"), (15.0, "Medium"), (18.0, "Hard")]
    )
    difficulty_top_label: str = "Expert"

    @classmethod
    def from_dict(cls, data: dict) -> "Config":
        """Create a configuration from a dictionary, ignoring unknown keys."""
        if not isinstance(data, dict):
            raise ValueError("configuration data must be a JSON object")
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        if "default_size" in kwargs:
            kwargs["default_size"] = tuple(kwargs["default_size"])
        if "complexity_thresholds" in kwargs:
            kwargs["complexity_thresholds"] = [
                (float(score), str(label)) for score, label in kwargs["complexity_thresholds"]
            ]
        return cls(**kwargs)

    @classmethod
    def from_json(cls, path: str) -> "Config":
        """Load configuration from a JSON file."""
        if not os.path.isfile(path):
            raise ValueError(f"configuration file not found: {path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
        return cls.from_dict(data)

    def to_dict(self) -> dict:
        """Return the configuration as a dictionary."""
        return asdict(self)


def load_config(path: str | None = None) -> Config:
    """Load configuration from ``path`` or return defaults when no file is given."""
    if path is None or not os.path.isfile(path):
        return Config()
    return Config.from_json(path)
