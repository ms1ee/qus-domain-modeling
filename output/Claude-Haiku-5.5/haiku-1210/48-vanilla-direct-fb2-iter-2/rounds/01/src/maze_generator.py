"""High-level maze generation API: generation and wall removal."""

import random
import time

import numpy as np

from algorithms.common import check_maze_format, count_components, farthest_point, normalize_size
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import SUPPORTED_GENERATORS

GENERATORS = {
    "dfs": generate_dfs_maze,
    "prim": generate_prim_maze,
}


def _removable_walls(maze):
    """Return (row, col) positions of interior walls lying between two open cells.

    Opening such a wall never disconnects the maze.
    """
    rows, cols = maze.shape
    if rows < 3 or cols < 3:
        return []
    inner_wall = maze[1:-1, 1:-1] == 1
    vertical_pass = (maze[:-2, 1:-1] == 0) & (maze[2:, 1:-1] == 0)
    horizontal_pass = (maze[1:-1, :-2] == 0) & (maze[1:-1, 2:] == 0)
    mask = inner_wall & (vertical_pass | horizontal_pass)
    return [(int(r) + 1, int(c) + 1) for r, c in np.argwhere(mask)]


def _error_result(name, message, elapsed):
    return {
        "success": False,
        "algorithm": name,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": elapsed,
        "statistics": {},
        "error": message,
    }


class MazeGenerator:
    """Facade for maze generation and post-processing."""

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze with the chosen algorithm ("dfs" or "prim").

        Args:
            algorithm: generator name.
            size: int or (rows, cols) matrix shape.
            start_point: [row, col] start (default [0, 0]).
            seed: optional random seed.

        Returns:
            dict with keys success, algorithm, maze_matrix, start_point, end_point,
            generation_time, statistics, error. On failure maze_matrix and points
            are None and error describes the problem.
        """
        started = time.perf_counter()
        name = algorithm.lower() if isinstance(algorithm, str) else repr(algorithm)
        try:
            if name not in GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm {algorithm!r}; "
                    f"choose from {', '.join(SUPPORTED_GENERATORS)}"
                )
            rows, cols = normalize_size(size)
            maze, start = GENERATORS[name]((rows, cols), start_point, seed)
            elapsed = time.perf_counter() - started
            end, _ = farthest_point(maze, tuple(start))
        except Exception as exc:  # the API must never crash on bad input
            return _error_result(name, str(exc), time.perf_counter() - started)

        open_cells = int(np.count_nonzero(maze == 0))
        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": list(start),
            "end_point": list(end),
            "generation_time": elapsed,
            "statistics": {
                "shape": list(maze.shape),
                "open_cells": open_cells,
                "wall_cells": int(maze.size - open_cells),
            },
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls that separate two open cells.

        Removing such a wall never disconnects the maze. The number removed
        equals wall_count when enough candidates exist, otherwise all candidates
        are removed.

        Args:
            maze_matrix: uint8 maze (0 path, 1 wall).
            wall_count: number of walls to remove (non-negative int).
            seed: optional random seed.

        Returns:
            New uint8 numpy array with the selected walls opened.

        Raises:
            TypeError / ValueError with a descriptive message for invalid input.
        """
        errors = check_maze_format(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        wall_count = int(wall_count)
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        original = maze_matrix.astype(np.uint8)
        maze = original.copy()
        candidates = _removable_walls(original)
        rng = random.Random(seed)
        rng.shuffle(candidates)
        for row, col in candidates[:wall_count]:
            maze[row, col] = 0

        if count_components(maze) > count_components(original):
            raise RuntimeError("wall removal unexpectedly disconnected the maze")
        return maze
