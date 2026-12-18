"""Configuration management for the maze project."""

import json
import os

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)


class Config:
    """Holds default settings. Values may be overridden per instance or from a JSON file."""

    default_size = 21
    default_start_point = [0, 0]
    default_iterations = 5
    default_algorithms = ["dfs", "bfs", "astar"]
    default_save_directory = os.path.join(_PROJECT_ROOT, "outputs", "mazes")
    evaluation_input_directory = os.path.join(_PROJECT_ROOT, "evaluation", "inputs")

    _FIELDS = (
        "default_size",
        "default_start_point",
        "default_iterations",
        "default_algorithms",
        "default_save_directory",
        "evaluation_input_directory",
    )

    def __init__(self, **overrides):
        for field in self._FIELDS:
            setattr(self, field, getattr(type(self), field))
        for key, value in overrides.items():
            if key in self._FIELDS:
                setattr(self, key, value)

    @classmethod
    def from_json(cls, path):
        """Create a Config from a JSON file. Unknown keys are ignored.

        Raises OSError or ValueError if the file cannot be read or parsed.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(**data)

    def to_dict(self):
        """Return the configuration as a plain dictionary."""
        return {field: getattr(self, field) for field in self._FIELDS}
