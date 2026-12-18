"""Configuration management for the maze project."""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_generator": "dfs",
    "default_solver": "astar",
    "default_size": [21, 21],
    "default_save_path": "mazes/maze.npy",
    "comparison_algorithms": ["dfs", "bfs", "astar"],
    "comparison_iterations": 3,
}


class Config:
    """Loads optional JSON settings and merges them over the defaults."""

    def __init__(self, config_path=None):
        self.config_path = config_path
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.load_error = None
        if config_path is not None:
            self.load()

    def load(self):
        """Load settings from the JSON file. Returns True on success."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError, TypeError) as exc:
            self.load_error = f"could not load config file: {exc}"
            return False
        if not isinstance(data, dict):
            self.load_error = "config file must contain a JSON object"
            return False
        self.settings.update(data)
        self.load_error = None
        return True

    def get(self, key, default=None):
        """Return a setting value or the default."""
        return self.settings.get(key, default)
