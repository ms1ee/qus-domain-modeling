"""Maze generation facade and post-processing (wall removal)."""

import numbers
import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import DEFAULT_START_POINT, PATH_VALUE, WALL_VALUE
from maze_validator import MazeValidator
from utils.grid_utils import (
    find_farthest_open_cell,
    is_connected,
    validate_cell_point,
    validate_size,
)

GENERATORS = {
    "dfs": DFSGenerator,
    "prim": PrimGenerator,
}


def _failure(message, algorithm=None):
    return {
        "success": False,
        "algorithm": algorithm,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
        "size": None,
        "error": message,
    }


class MazeGenerator:
    """Generates mazes and performs wall-removal post-processing.

    Notes:
        ``size`` is the number of cells per side. The returned maze matrix has
        shape (2*size+1, 2*size+1). ``start_point`` is given in cell coordinates;
        the returned ``start_point`` and ``end_point`` are [row, col] coordinates
        in the maze matrix.
    """

    def __init__(self):
        self.name = "MazeGenerator"
        self.last_removed = 0
        self.connectivity_verified = False

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: Number of cells per side (positive integer).
            start_point: [row, col] start cell (default [0, 0]).
            seed: Optional random seed for reproducibility.

        Returns:
            dict: success, algorithm, maze_matrix (uint8 ndarray), start_point,
                  end_point, generation_time (seconds), size, error.
        """
        if start_point is None:
            start_point = list(DEFAULT_START_POINT)
        if not isinstance(algorithm, str) or algorithm.lower() not in GENERATORS:
            return _failure(
                f"unknown algorithm {algorithm!r}; choose from {sorted(GENERATORS)}",
                algorithm if isinstance(algorithm, str) else None,
            )
        key = algorithm.lower()
        try:
            size_int = validate_size(size)
            cell_start = validate_cell_point(start_point, size_int, "start_point")
        except (TypeError, ValueError) as exc:
            return _failure(str(exc), key)

        try:
            began = time.perf_counter()
            generator = GENERATORS[key](size_int, cell_start, seed)
            maze = generator.generate().astype(np.uint8)
            elapsed = time.perf_counter() - began
        except Exception as exc:  # defensive: never crash the caller
            return _failure(f"generation failure: {exc}", key)

        matrix_start = [2 * cell_start[0] + 1, 2 * cell_start[1] + 1]
        matrix_end = find_farthest_open_cell(maze, matrix_start)
        return {
            "success": True,
            "algorithm": key,
            "maze_matrix": maze,
            "start_point": matrix_start,
            "end_point": matrix_end,
            "generation_time": float(elapsed),
            "size": size_int,
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove up to wall_count interior walls while keeping the maze connected.

        Args:
            maze_matrix: Connected 2D 0/1 maze matrix.
            wall_count: Maximum number of walls to remove (non-negative int).
            seed: Optional random seed.

        Returns:
            numpy.ndarray: Optimized uint8 maze matrix.

        Raises:
            TypeError / ValueError: For invalid wall_count or maze input.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, numbers.Integral):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        errors = MazeValidator.check_structure(maze_matrix)
        if errors:
            raise ValueError("invalid maze matrix: " + "; ".join(errors))
        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        if not is_connected(maze):
            raise ValueError("maze must be connected before wall removal")

        original_walls = int(np.count_nonzero(maze == WALL_VALUE))
        rows, cols = maze.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] == WALL_VALUE:
                    vertical = maze[r - 1, c] == PATH_VALUE and maze[r + 1, c] == PATH_VALUE
                    horizontal = maze[r, c - 1] == PATH_VALUE and maze[r, c + 1] == PATH_VALUE
                    if vertical or horizontal:
                        candidates.append((r, c))

        rng = random.Random(seed)
        rng.shuffle(candidates)
        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            maze[r, c] = PATH_VALUE
            if is_connected(maze):
                removed += 1
            else:
                maze[r, c] = WALL_VALUE

        remaining = int(np.count_nonzero(maze == WALL_VALUE))
        self.last_removed = original_walls - remaining
        self.connectivity_verified = is_connected(maze)
        return maze
