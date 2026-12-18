"""Configuration management for the maze project (defaults plus optional JSON file)."""

import json
import os

DEFAULT_DISCONNECTED_MAZE_PATH = "evaluation/inputs/disconnected_maze.npy"

DEFAULT_SETTINGS = {
    "default_start_point": [0, 0],
    "default_wall_count": 10,
    "default_iterations": 3,
    "generation_algorithms": ["dfs", "prim"],
    "solver_algorithms": ["dfs", "bfs", "astar"],
    "default_save_format": "npy",
    "disconnected_maze_path": DEFAULT_DISCONNECTED_MAZE_PATH,
    "random_seed": None,
}


class Config:
    """Holds project settings. Missing or broken config files fall back to defaults."""

    def __init__(self, config_path="", settings=None):
        self.config_path = str(config_path) if config_path else ""
        self.settings = dict(DEFAULT_SETTINGS)
        self.load_error = None
        if settings:
            self.settings.update(settings)

    def get(self, key, default=None):
        """Return a setting value or the given default."""
        return self.settings.get(key, default)

    @classmethod
    def load(cls, config_path):
        """Load settings from a JSON file. Errors are recorded in ``load_error``."""
        config = cls(config_path)
        if not config_path or not os.path.isfile(config_path):
            config.load_error = f"config file not found: {config_path}"
            return config
        try:
            with open(config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            config.load_error = f"could not read config file: {exc}"
            return config
        if not isinstance(data, dict):
            config.load_error = "config file must contain a JSON object"
            return config
        config.settings.update(data)
        return config

    def save(self, path=None):
        """Write current settings to a JSON file. Returns True on success."""
        target = path or self.config_path
        if not target:
            return False
        try:
            with open(target, "w", encoding="utf-8") as fh:
                json.dump(self.settings, fh, indent=2)
        except OSError:
            return False
        return True
