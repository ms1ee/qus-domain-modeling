"""Configuration management for the maze project."""

import json
from copy import deepcopy

DEFAULT_START_POINT = [0, 0]
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_SETTINGS = {
    "default_maze_size": 21,
    "default_iterations": 5,
    "random_seed": None,
    "complexity_thresholds": {"easy": 20.0, "medium": 50.0, "hard": 100.0},
}


class Config:
    """Holds default start point and tunable settings; can be loaded from JSON."""

    def __init__(self, default_start_point=None, settings=None):
        if default_start_point is None:
            default_start_point = DEFAULT_START_POINT
        self.default_start_point = [int(v) for v in default_start_point]
        merged = deepcopy(DEFAULT_SETTINGS)
        if settings:
            merged.update(settings)
        self.settings = merged

    def get(self, key, default=None):
        """Return a setting value or the default when the key is absent."""
        return self.settings.get(key, default)

    @classmethod
    def from_json(cls, path):
        """Load configuration from a JSON file.

        Raises ValueError with a descriptive message when the file is invalid.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read configuration file {path!r}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        start = data.get("default_start_point", DEFAULT_START_POINT)
        if not isinstance(start, list) or len(start) != 2:
            raise ValueError("default_start_point must be a [row, column] list")
        return cls(default_start_point=start, settings=data.get("settings", {}))

    def to_json(self, path):
        """Write the configuration to a JSON file."""
        payload = {
            "default_start_point": self.default_start_point,
            "settings": self.settings,
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
