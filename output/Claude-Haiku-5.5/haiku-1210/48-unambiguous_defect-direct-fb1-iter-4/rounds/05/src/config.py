"""Configuration constants for the maze project.

Coordinate convention: every coordinate is a [row, column] pair.
Maze convention: 0 = open path, 1 = wall.
"""

from pathlib import Path

WALL = 1
PATH = 0

# Cell-level step vectors in [row, column] order: up, down, left, right.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

DEFAULT_START_POINT = (0, 0)

MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3
DEFAULT_WALL_REMOVAL_COUNT = 10

MAZE_FILE_SUFFIX = ".npy"
METADATA_FILE_SUFFIX = ".json"

# complexity_score = size * sqrt(total_cells) + path * path_length
#                    + structure * (branch_points + dead_ends)
COMPLEXITY_WEIGHTS = {"size": 0.5, "path": 0.3, "structure": 0.2}

# (upper bound of score, label); scores at or above the last bound are EXPERT_DIFFICULTY.
DIFFICULTY_THRESHOLDS = ((20.0, "Easy"), (40.0, "Medium"), (70.0, "Hard"))
EXPERT_DIFFICULTY = "Expert"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DISCONNECTED_MAZE_PATH = PROJECT_ROOT / "evaluation" / "inputs" / "disconnected_maze.npy"
