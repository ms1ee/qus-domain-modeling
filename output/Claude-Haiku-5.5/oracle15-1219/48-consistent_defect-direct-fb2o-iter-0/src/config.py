"""Configuration management for the maze problem project."""

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
EVALUATION_INPUT_DIR = os.path.join(PROJECT_ROOT, "evaluation", "inputs")
DISCONNECTED_MAZE_PATH = os.path.join(EVALUATION_INPUT_DIR, "disconnected_maze.npy")

# Maze encoding: 0 = passable path, 1 = wall.
MAZE_PATH_VALUE = 0
MAZE_WALL_VALUE = 1

MIN_MAZE_DIMENSION = 3
MAX_MAZE_DIMENSION = 5000

DFS_DEFAULT_START = (0, 0)
PRIM_DEFAULT_START = (1, 1)

DEFAULT_ITERATIONS = 5

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
ALGORITHM_ALIASES = {"a*": "astar", "a_star": "astar", "a-star": "astar"}

# (upper bound of score, difficulty label), evaluated in order
COMPLEXITY_DIFFICULTY_LEVELS = ((15.0, "Easy"), (30.0, "Medium"), (float("inf"), "Hard"))

JSON_EXTENSION = ".json"
NPY_EXTENSION = ".npy"
