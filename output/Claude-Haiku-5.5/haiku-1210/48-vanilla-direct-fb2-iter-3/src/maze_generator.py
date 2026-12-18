"""Maze generation facade with post-processing (wall removal)."""

import random
import time

import numpy as np

from algorithms.common import (
    check_maze_array,
    count_open_regions,
    cell_grid_shape,  # noqa: F401  (re-exported for convenience)
    normalize_point,
    normalize_size,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import DEFAULT_START_POINT


class MazeGenerator:
    """Generate mazes with DFS or PRIM and optionally remove walls."""

    GENERATORS = {
        "dfs": generate_dfs_maze,
        "prim": generate_prim_maze,
    }

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: ``"dfs"`` or ``"prim"``.
            size: integer or ``(rows, cols)``; even values are increased by one.
            start_point: ``[row, col]`` starting coordinate (default ``[0, 0]``).
                It is snapped down to the nearest logical cell (even coordinate).
            seed: optional random seed for reproducibility.

        Returns:
            dict with ``success``, ``error``, ``maze_matrix`` (uint8 ndarray of
            0/1), ``start_point``, ``end_point``, ``generation_time`` (seconds),
            ``algorithm`` and ``size``.
        """
        if start_point is None:
            start_point = list(DEFAULT_START_POINT)
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in self.GENERATORS:
            return self._error(
                f"unsupported generation algorithm {algorithm!r}; "
                f"choose from {sorted(self.GENERATORS)}"
            )
        try:
            shape = normalize_size(size)
            row, col = normalize_point(start_point, shape, "start_point")
            start_cell = (row // 2, col // 2)
            rng = random.Random(seed)
            started = time.perf_counter()
            maze = self.GENERATORS[name](shape, start_cell, rng)
            elapsed = time.perf_counter() - started
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))

        rows, cols = shape
        start = [2 * start_cell[0], 2 * start_cell[1]]
        end = [rows - 1, cols - 1]
        if end == start:
            end = [0, 0]
        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "maze_matrix": maze.astype(np.uint8),
            "start_point": start,
            "end_point": end,
            "generation_time": float(elapsed),
            "size": [rows, cols],
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove up to ``wall_count`` walls (1 -> 0) from a maze.

        Only walls lying between two open cells are candidates, so removing
        them can never disconnect the maze. Returns a new uint8 array; the
        input is not modified.

        Raises:
            TypeError: if ``wall_count`` is not an integer or the matrix is not numeric.
            ValueError: if ``wall_count`` is negative or the matrix is invalid.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")
        check_maze_array(maze_matrix)

        original = np.array(maze_matrix, dtype=np.uint8, copy=True)
        maze = original.copy()
        rows, cols = maze.shape

        candidates = []
        for row in range(rows):
            for col in range(cols):
                if maze[row, col] != 1:
                    continue
                horizontal = (0 < col < cols - 1
                              and maze[row, col - 1] == 0 and maze[row, col + 1] == 0)
                vertical = (0 < row < rows - 1
                            and maze[row - 1, col] == 0 and maze[row + 1, col] == 0)
                if horizontal or vertical:
                    candidates.append((row, col))

        rng = random.Random(seed)
        target = min(int(wall_count), len(candidates))
        chosen = rng.sample(candidates, target) if target else []
        walls_before = int(np.count_nonzero(maze == 1))
        for row, col in chosen:
            maze[row, col] = 0
        removed = walls_before - int(np.count_nonzero(maze == 1))
        if removed != target:
            raise RuntimeError("wall removal did not remove the expected number of walls")

        if count_open_regions(maze) > count_open_regions(original):
            raise RuntimeError("wall removal broke maze connectivity")
        return maze
