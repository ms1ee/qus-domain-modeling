"""Configuration management for the maze project."""

import copy
import json

DEFAULT_SETTINGS = {
    "default_maze_size": [11, 11],
    "dfs_start_point": [0, 0],
    "prim_start_point": [1, 1],
    "default_wall_removal_count": 0,
    "performance_iterations": 3,
    "default_algorithms": ["dfs", "bfs", "astar"],
    "json_indent": 2,
}


class Config:
    """Holds configurable settings with sensible defaults."""

    def __init__(self, settings=None):
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if settings:
            self.settings.update(settings)

    def get(self, key, default=None):
        """Return the value for ``key`` or ``default`` when missing."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a configuration value."""
        self.settings[key] = value

    def save(self, path):
        """Save the settings to a JSON file and return a status dict."""
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle,
                          indent=self.settings.get("json_indent", 2))
            return {"success": True, "path": path, "error_message": None}
        except OSError as exc:
            return {"success": False, "path": path,
                    "error_message": f"cannot save config: {exc}"}

    @classmethod
    def load(cls, path):
        """Load settings from a JSON file.

        Raises:
            ValueError: if the file cannot be read or does not contain a JSON object.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot load config {path!r}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("config file must contain a JSON object")
        return cls(data)
