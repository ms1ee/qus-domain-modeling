"""Configuration management for the maze project."""

import json
import os

DEFAULT_START_POINT = [0, 0]
DEFAULT_ITERATIONS = 5
MIN_MAZE_SIZE = 3
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
EVALUATION_INPUT_DIR = os.path.join("evaluation", "inputs")
DISCONNECTED_MAZE_FILE = os.path.join(EVALUATION_INPUT_DIR, "disconnected_maze.npy")


class Config:
    """Holds configurable defaults used by the generators and analyzers."""

    def __init__(self, default_start_point=None, default_iterations=None):
        if default_start_point is None:
            default_start_point = DEFAULT_START_POINT
        if default_iterations is None:
            default_iterations = DEFAULT_ITERATIONS
        self.default_start_point = self._validate_start(default_start_point)
        self.default_iterations = self._validate_iterations(default_iterations)

    @staticmethod
    def _validate_start(point):
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError("default_start_point must be a [row, column] pair")
        if any(isinstance(v, bool) or not isinstance(v, int) for v in point):
            raise ValueError("default_start_point components must be integers")
        return [int(point[0]), int(point[1])]

    @staticmethod
    def _validate_iterations(value):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError("default_iterations must be a positive integer")
        return value

    def to_dict(self):
        """Return the configuration as a plain dictionary."""
        return {
            "default_start_point": list(self.default_start_point),
            "default_iterations": self.default_iterations,
        }

    @classmethod
    def from_json(cls, path):
        """Load configuration from a JSON file.

        Raises ValueError if the file cannot be read or contains invalid values.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read configuration file {path!r}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(
            default_start_point=data.get("default_start_point", DEFAULT_START_POINT),
            default_iterations=data.get("default_iterations", DEFAULT_ITERATIONS),
        )

    def save_json(self, path):
        """Write the configuration to a JSON file."""
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
        except OSError as exc:
            raise ValueError(f"cannot write configuration file {path!r}: {exc}") from exc
        return path
