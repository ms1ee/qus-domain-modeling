"""Maze generation facade and post-processing (random wall removal)."""

import time

import numpy as np

import config
from algorithms.common import (
    PATH,
    WALL,
    as_maze,
    normalize_algorithm,
    reachable_cells,
    to_point,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze


def _max_cell(n):
    """Largest odd index that is a cell position inside the border (n >= 3)."""
    limit = n - 2
    return limit if limit % 2 == 1 else limit - 1


def _snap(value, n):
    """Snap a coordinate to the nearest cell position inside [1, _max_cell(n)]."""
    value = min(max(int(value), 1), _max_cell(n))
    if value % 2 == 0:
        value += 1
    return value


def normalize_size(size):
    """Return (rows, cols) positive ints from an int or (rows, cols) pair.

    The requested shape is preserved; for even dimensions the last row/column
    is kept as wall border.
    """
    if isinstance(size, (bool, np.bool_)):
        raise ValueError("size must be an integer or a pair of integers, not a boolean")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif (
        isinstance(size, (tuple, list, np.ndarray))
        and len(size) == 2
        and all(isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in size)
    ):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise ValueError("size must be a positive integer or a pair of integers (rows, cols)")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    minimum = config.MIN_MAZE_SIZE
    if rows < minimum or cols < minimum:
        raise ValueError(f"maze size must be at least {minimum}x{minimum}, got {rows}x{cols}")
    return rows, cols


def _error_result(message, algorithm=None):
    return {
        "success": False,
        "algorithm": algorithm,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "size": None,
        "generation_time": 0.0,
        "error": message,
    }


class MazeGenerator:
    """Generates and post-processes mazes."""

    ALGORITHMS = {"dfs": generate_dfs_maze, "prim": generate_prim_maze}

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=config.DEFAULT_START_POINT):
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); the returned matrix has exactly this shape.
            start_point: [row, col] start; defaults to [0, 0] (snapped to the
                nearest open cell). Out-of-bounds values are rejected.

        Returns dict with success, algorithm, maze_matrix (uint8, 0/1),
        start_point ([row, col]), end_point ([row, col]), size, generation_time
        (seconds) and error (None or message).
        """
        try:
            name = normalize_algorithm(algorithm, self.ALGORITHMS)
            rows, cols = normalize_size(size)
            if start_point is None:
                start_point = config.DEFAULT_START_POINT
            raw_start = to_point(start_point, (rows, cols), "start_point")
            start = (_snap(raw_start[0], rows), _snap(raw_start[1], cols))
        except (ValueError, TypeError) as exc:
            return _error_result(str(exc), algorithm if isinstance(algorithm, str) else None)

        generator = self.ALGORITHMS[name]
        began = time.perf_counter()
        maze, _state = generator(rows, cols, start, self.rng)
        elapsed = time.perf_counter() - began

        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": maze.astype(np.uint8),
            "start_point": [start[0], start[1]],
            "end_point": [_max_cell(rows), _max_cell(cols)],
            "size": [rows, cols],
            "generation_time": float(elapsed),
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove up to wall_count interior walls that join two open cells.

        Removing such walls only adds passages, so connectivity is preserved;
        this is verified after removal. Returns the optimized uint8 maze.
        The number of walls actually removed is stored in last_removed_count.

        Raises ValueError/TypeError for invalid inputs.
        """
        maze = as_maze(maze_matrix).copy()
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = maze.shape
        open_cells = np.argwhere(maze == PATH)
        if len(open_cells) == 0:
            raise ValueError("maze has no open cells")
        start = (int(open_cells[0][0]), int(open_cells[0][1]))
        reachable_before = reachable_cells(maze, start)
        open_before = len(open_cells)

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] != WALL:
                    continue
                vertical = maze[r - 1, c] == PATH and maze[r + 1, c] == PATH
                horizontal = maze[r, c - 1] == PATH and maze[r, c + 1] == PATH
                if vertical or horizontal:
                    candidates.append((r, c))

        count = min(int(wall_count), len(candidates))
        if count > 0:
            chosen = self.rng.choice(len(candidates), size=count, replace=False)
            for idx in chosen:
                r, c = candidates[int(idx)]
                maze[r, c] = PATH

        removed = int(np.count_nonzero(maze == PATH)) - open_before
        if removed != count:
            raise RuntimeError("wall removal verification failed")
        if not reachable_before.issubset(reachable_cells(maze, start)):
            raise RuntimeError("wall removal broke maze connectivity")

        self.last_removed_count = count
        return maze
