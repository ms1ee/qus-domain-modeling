"""Configuration management for the maze project."""

import copy
import json

DEFAULT_CONFIG = {
    "min_maze_size": 3,
    "max_maze_size": 2001,
    "default_dfs_start": [0, 0],
    "default_prim_start": [1, 1],
    "default_iterations": 3,
    "max_iterations": 1000,
    "default_algorithms": ["dfs", "bfs", "astar"],
    "default_save_directory": "mazes",
    # Difficulty thresholds applied to the complexity score (lower bound of each level).
    "difficulty_thresholds": {"easy": 10.0, "medium": 25.0, "hard": 50.0},
    # Maze side length whose complexity factor equals 1.0. Larger mazes are scaled down.
    "complexity_reference_size": 10,
}

# Neighbour offsets in [row, column] format: North, South, West, East.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class Config:
    """Holds configuration values with defaults and optional overrides."""

    def __init__(self, overrides=None):
        self._data = copy.deepcopy(DEFAULT_CONFIG)
        if overrides is not None:
            if not isinstance(overrides, dict):
                raise TypeError("configuration overrides must be a dictionary")
            self._data.update(overrides)

    def get(self, key, default=None):
        """Return a copy of the configuration value for ``key``."""
        return copy.deepcopy(self._data.get(key, default))

    def set(self, key, value):
        """Set a configuration value."""
        self._data[key] = value

    def as_dict(self):
        """Return a deep copy of all configuration values."""
        return copy.deepcopy(self._data)

    @classmethod
    def from_json(cls, path):
        """Create a configuration from a JSON file containing a dictionary."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read configuration file '{path}': {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(data)


CONFIG = Config()
