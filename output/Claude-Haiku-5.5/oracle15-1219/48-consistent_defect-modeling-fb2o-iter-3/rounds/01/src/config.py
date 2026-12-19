"""Configuration management for the maze project."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

NUMPY_VERSION = "1.23.4"
MIN_MAZE_SIZE = 3
DEFAULT_ITERATIONS = 5
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
SUPPORTED_SAVE_EXTENSIONS = (".json", ".npy")


@dataclass
class Config:
    """Runtime configuration shared by the maze modules."""

    default_start_dfs: list = field(default_factory=lambda: [0, 0])
    default_start_prim: list = field(default_factory=lambda: [1, 1])
    numpy_version: str = NUMPY_VERSION
    min_maze_size: int = MIN_MAZE_SIZE
    default_iterations: int = DEFAULT_ITERATIONS

    def to_dict(self) -> dict:
        """Return the configuration as a plain dictionary."""
        return {
            "default_start_dfs": list(self.default_start_dfs),
            "default_start_prim": list(self.default_start_prim),
            "numpy_version": self.numpy_version,
            "min_maze_size": self.min_maze_size,
            "default_iterations": self.default_iterations,
        }

    @classmethod
    def from_json(cls, path: str) -> "Config":
        """Load configuration values from a JSON file.

        Missing keys fall back to defaults. Raises ValueError on invalid content.
        """
        if not os.path.isfile(path):
            raise ValueError(f"configuration file not found: {path}")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid configuration JSON: {exc}") from exc
        if not isinstance(payload, dict):
            raise ValueError("configuration JSON must contain an object")
        defaults = cls()
        return cls(
            default_start_dfs=list(payload.get("default_start_dfs", defaults.default_start_dfs)),
            default_start_prim=list(payload.get("default_start_prim", defaults.default_start_prim)),
            numpy_version=str(payload.get("numpy_version", NUMPY_VERSION)),
            min_maze_size=int(payload.get("min_maze_size", MIN_MAZE_SIZE)),
            default_iterations=int(payload.get("default_iterations", DEFAULT_ITERATIONS)),
        )
