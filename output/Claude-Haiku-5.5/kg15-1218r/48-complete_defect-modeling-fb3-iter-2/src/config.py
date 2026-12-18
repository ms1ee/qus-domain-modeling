"""Configuration management for the maze project."""

import copy
import json

MIN_MAZE_SIZE = 3

DEFAULT_CONFIG = {
    "default_start_point": [0, 0],
    "min_maze_size": MIN_MAZE_SIZE,
    "default_iterations": 3,
    "default_algorithms": ["dfs", "bfs", "astar"],
    "random_seed": None,
    "default_wall_count": 10,
    "difficulty_thresholds": {"easy": 30.0, "medium": 55.0, "hard": 80.0},
}


class Config:
    """Holds configuration settings with defaults and JSON persistence."""

    def __init__(self, settings=None):
        self.settings = copy.deepcopy(DEFAULT_CONFIG)
        self.load_error = None
        if settings:
            if not isinstance(settings, dict):
                self.load_error = "settings must be a dictionary; defaults used"
            else:
                self.settings.update(settings)

    def get(self, key, default=None):
        """Return a configuration value or the provided default."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a configuration value."""
        self.settings[key] = value

    @classmethod
    def from_json(cls, path):
        """Create a Config from a JSON file. Falls back to defaults on error."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            config = cls()
            config.load_error = f"Could not read configuration '{path}': {exc}"
            return config
        if not isinstance(data, dict):
            config = cls()
            config.load_error = "Configuration file must contain a JSON object"
            return config
        return cls(data)

    def to_json(self, path):
        """Write the settings to a JSON file. Returns True on success."""
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
            return True
        except OSError:
            return False


def load_config(path=None):
    """Load configuration from a JSON path, or return defaults if path is None."""
    if path is None:
        return Config()
    return Config.from_json(path)
