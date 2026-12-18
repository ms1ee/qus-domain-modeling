"""Configuration management for the maze system.

Settings can be provided programmatically or loaded from a JSON file.
"""

import json
import os

DEFAULT_START_POINT = [0, 0]
DEFAULT_SAVE_PATH = os.path.join("output", "mazes")
DEFAULT_ALGORITHM = "dfs"
DEFAULT_MAZE_SIZE = 21
DEFAULT_ITERATIONS = 5


def _check_start_point(point):
    """Validate a [row, column] start point taken from configuration."""
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError("default_start_point must be a [row, column] list")
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("default_start_point values must be integers")
    return [int(point[0]), int(point[1])]


class Configuration:
    """Holds default settings used by the generator, data manager and analyzer."""

    def __init__(self, default_start_point=None, default_save_path=None,
                 default_algorithm=None, default_iterations=None, config_file=None):
        if default_start_point is None:
            default_start_point = DEFAULT_START_POINT
        self.default_start_point = _check_start_point(list(default_start_point))
        self.default_save_path = default_save_path or DEFAULT_SAVE_PATH
        self.default_algorithm = default_algorithm or DEFAULT_ALGORITHM
        self.default_iterations = (DEFAULT_ITERATIONS if default_iterations is None
                                   else int(default_iterations))
        self.config_file = config_file

    @classmethod
    def from_file(cls, path):
        """Load configuration from a JSON file.

        Raises:
            OSError: if the file cannot be read.
            ValueError: if the JSON content is malformed or invalid.
        """
        with open(path, "r", encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON in configuration file: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(
            default_start_point=data.get("default_start_point"),
            default_save_path=data.get("default_save_path"),
            default_algorithm=data.get("default_algorithm"),
            default_iterations=data.get("default_iterations"),
            config_file=path,
        )

    def to_dict(self):
        """Return the configuration as a plain dictionary."""
        return {
            "default_start_point": list(self.default_start_point),
            "default_save_path": self.default_save_path,
            "default_algorithm": self.default_algorithm,
            "default_iterations": self.default_iterations,
        }

    def save(self, path=None):
        """Write the configuration to a JSON file and return the path used."""
        target = path or self.config_file or os.path.join("config.json")
        directory = os.path.dirname(os.path.abspath(target))
        os.makedirs(directory, exist_ok=True)
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        self.config_file = target
        return target
