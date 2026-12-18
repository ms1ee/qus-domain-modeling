"""Configuration management for the maze project.

Settings are stored in a dictionary and can be loaded from or saved to
JSON files.
"""
import copy
import json

DEFAULT_SETTINGS = {
    "default_size": 21,
    "default_algorithm": "dfs",
    "default_start_point": [0, 0],
    "default_solver": "astar",
    "default_iterations": 5,
    "wall_removal_count": 0,
    "data_directory": "data",
    "random_seed": None,
}


class Config:
    """Holds project settings with defaults that can be overridden."""

    def __init__(self, settings=None):
        """Create a configuration, optionally overriding default settings.

        Args:
            settings: Optional dict of settings overriding the defaults.

        Raises:
            ValueError: If settings is not a dict or None.
        """
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if settings is not None:
            if not isinstance(settings, dict):
                raise ValueError("settings must be a dict")
            self.settings.update(copy.deepcopy(settings))

    def get(self, key, default=None):
        """Return the value of a setting, or default if it is missing."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set the value of a setting."""
        self.settings[key] = value

    @classmethod
    def from_file(cls, path):
        """Load a configuration from a JSON file.

        Args:
            path: Path to the JSON configuration file.

        Returns:
            A Config instance.

        Raises:
            ValueError: If the file cannot be read or is not a JSON object.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read config file '{path}': {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"config file '{path}' must contain a JSON object")
        return cls(data)

    def save(self, path):
        """Save the current settings to a JSON file.

        Args:
            path: Destination path.

        Returns:
            True on success.

        Raises:
            ValueError: If the file cannot be written.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except (OSError, TypeError) as exc:
            raise ValueError(f"cannot write config file '{path}': {exc}") from exc
        return True
