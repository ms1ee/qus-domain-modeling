"""Configuration management for the maze project.

Holds shared constants (cell encoding, supported algorithms, size limits)
and a small JSON-backed Configuration class.
"""

import copy
import json
import os

WALL = 1
OPEN = 0
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001
DEFAULT_START_POINT = [0, 0]
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_SETTINGS = {
    "default_maze_size": 21,
    "default_wall_count": 10,
    "default_iterations": 3,
    "default_algorithms": ["dfs", "bfs", "astar"],
    "random_seed": None,
    "default_save_dir": "mazes",
}


class Configuration:
    """Holds default start point and settings; can be read from a JSON file."""

    def __init__(self, default_start_point=None, settings=None):
        self.load_error = None
        if default_start_point is None:
            default_start_point = DEFAULT_START_POINT
        if len(default_start_point) != 2:
            raise ValueError("default_start_point must contain exactly two entries")
        self.default_start_point = [int(default_start_point[0]), int(default_start_point[1])]
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if settings is not None:
            if not isinstance(settings, dict):
                raise TypeError("settings must be a JSON object")
            self.settings.update(settings)

    def get(self, key, default=None):
        """Return a setting value or the default."""
        return self.settings.get(key, default)

    def to_dict(self):
        """Return the configuration as a plain dictionary."""
        return {
            "default_start_point": list(self.default_start_point),
            "settings": copy.deepcopy(self.settings),
        }

    def save_to_file(self, path):
        """Write the configuration to a JSON file. Returns True on success."""
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
        except OSError:
            return False
        return True

    @classmethod
    def from_file(cls, path):
        """Load configuration from a JSON file.

        On any failure a default configuration is returned and the reason is
        stored in ``load_error``.
        """
        if not os.path.isfile(path):
            config = cls()
            config.load_error = f"configuration file not found: {path}"
            return config
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            config = cls()
            config.load_error = f"failed to read configuration: {exc}"
            return config
        if not isinstance(data, dict):
            config = cls()
            config.load_error = "configuration root must be a JSON object"
            return config
        try:
            return cls(data.get("default_start_point"), data.get("settings"))
        except (TypeError, ValueError) as exc:
            config = cls()
            config.load_error = f"invalid configuration values: {exc}"
            return config
