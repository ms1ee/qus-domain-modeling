"""Configuration management for the maze problem project."""

from copy import deepcopy

DEFAULT_START_DFS = [0, 0]
DEFAULT_START_PRIM = [1, 1]
DEFAULT_MAZE_SIZE = (21, 21)
DEFAULT_ITERATIONS = 3
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
PATH_VALUE = 1
WALL_VALUE = 0


class Configuration:
    """Holds configurable defaults for generation, solving and analysis."""

    def __init__(self):
        self.default_start_dfs = list(DEFAULT_START_DFS)
        self.default_start_prim = list(DEFAULT_START_PRIM)
        self.settings = {
            "default_maze_size": list(DEFAULT_MAZE_SIZE),
            "default_iterations": DEFAULT_ITERATIONS,
            "supported_generators": list(SUPPORTED_GENERATORS),
            "supported_solvers": list(SUPPORTED_SOLVERS),
        }

    def get(self, key, default=None):
        """Return a configuration setting by key."""
        return deepcopy(self.settings.get(key, default))

    def set(self, key, value):
        """Set a configuration setting."""
        self.settings[key] = deepcopy(value)

    def to_dict(self):
        """Return the configuration as a plain dictionary."""
        return {
            "default_start_dfs": list(self.default_start_dfs),
            "default_start_prim": list(self.default_start_prim),
            "settings": deepcopy(self.settings),
        }
