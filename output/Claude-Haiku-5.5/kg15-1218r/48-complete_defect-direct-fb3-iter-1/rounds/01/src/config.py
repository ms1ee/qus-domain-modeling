"""Configuration defaults for the maze project."""

import json


class Config:
    """Default settings used across the maze system."""

    WALL_VALUE = 1
    OPEN_VALUE = 0
    DEFAULT_MAZE_SIZE = 21
    DEFAULT_START_POINT = [0, 0]
    MAX_MAZE_DIMENSION = 1001
    DEFAULT_ITERATIONS = 5
    DEFAULT_WALL_REMOVAL = 10
    GENERATION_ALGORITHMS = ("dfs", "prim")
    SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")
    DEFAULT_SAVE_DIR = "data/mazes"
    METADATA_SUFFIX = ".meta.json"


def load_config(path=None):
    """Return configuration settings as a dict.

    If ``path`` is given, values from the JSON object at ``path`` override
    the defaults for keys that already exist. Raises ValueError for
    malformed JSON content and OSError for unreadable files.
    """
    settings = {name: getattr(Config, name) for name in dir(Config) if name.isupper()}
    if path is None:
        return settings
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"configuration file is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in data.items():
        if key in settings:
            settings[key] = value
    return settings
