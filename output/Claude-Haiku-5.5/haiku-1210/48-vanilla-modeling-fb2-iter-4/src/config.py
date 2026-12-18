"""Configuration management for maze generation and solving."""

import json
import os

DEFAULT_START_POINT = [0, 0]
DEFAULT_SIZE = 21
DEFAULT_CONFIG_FILE = "config.json"
DISCONNECTED_MAZE_PATH = os.path.join("evaluation", "inputs", "disconnected_maze.npy")
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")


class Config:
    """Holds default generation/solving settings and persists them as JSON.

    Attributes:
        default_start_point: [row, column] default start point.
        default_size: default maze size.
        config_file: default JSON file path.
    """

    def __init__(self, default_start_point=None, default_size=DEFAULT_SIZE,
                 config_file=DEFAULT_CONFIG_FILE):
        self.default_start_point = list(DEFAULT_START_POINT)
        self.default_size = DEFAULT_SIZE
        self.config_file = config_file
        if default_start_point is not None:
            self.set_start_point(default_start_point)
        if default_size is not None:
            self.set_size(default_size)

    def set_start_point(self, point):
        """Set the default start point after validating it."""
        if (not isinstance(point, (list, tuple)) or len(point) != 2
                or not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0
                           for v in point)):
            raise ValueError("default_start_point must be a [row, column] pair of non-negative ints")
        self.default_start_point = [int(point[0]), int(point[1])]

    def set_size(self, size):
        """Set the default maze size after validating it."""
        if isinstance(size, bool) or not isinstance(size, int) or size < 3:
            raise ValueError("default_size must be an integer >= 3")
        self.default_size = size

    def to_dict(self):
        return {
            "default_start_point": list(self.default_start_point),
            "default_size": self.default_size,
        }

    def load(self, path=None):
        """Load settings from a JSON file. Returns a status dict."""
        target = path or self.config_file
        if not os.path.isfile(target):
            return {"loaded": False, "error": f"config file not found: '{target}'"}
        try:
            with open(target, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if "default_start_point" in data:
                self.set_start_point(data["default_start_point"])
            if "default_size" in data:
                self.set_size(data["default_size"])
        except (OSError, ValueError, TypeError) as exc:
            return {"loaded": False, "error": f"invalid config file: {exc}"}
        return {"loaded": True, "error": None}

    def save(self, path=None):
        """Save settings to a JSON file. Returns a status dict."""
        target = path or self.config_file
        try:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
        except OSError as exc:
            return {"saved": False, "error": f"failed to write config: {exc}"}
        return {"saved": True, "error": None}
