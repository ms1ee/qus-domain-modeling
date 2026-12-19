"""Configuration management for the maze generation and solving project."""

import json
from dataclasses import asdict, dataclass, field, fields


@dataclass
class Config:
    """Holds default settings used across the maze project."""

    default_generation_size: int = 10
    default_start_dfs: list = field(default_factory=lambda: [0, 0])
    default_start_prim: list = field(default_factory=lambda: [1, 1])
    default_iterations: int = 3
    default_algorithms: list = field(default_factory=lambda: ["dfs", "bfs", "astar"])
    default_wall_count: int = 5

    @classmethod
    def from_dict(cls, data):
        """Create a configuration from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in known})

    @classmethod
    def from_json(cls, path):
        """Load a configuration from a JSON file."""
        with open(path, "r", encoding="utf-8") as handle:
            return cls.from_dict(json.load(handle))

    def to_dict(self):
        """Return the configuration as a plain dictionary."""
        return asdict(self)


DEFAULT_CONFIG = Config()
