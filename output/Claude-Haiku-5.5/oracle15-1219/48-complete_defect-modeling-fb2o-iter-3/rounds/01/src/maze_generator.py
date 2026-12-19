"""Maze generation facade and post-processing (wall removal)."""

import numbers
import random

import numpy as np

from config import (
    WALL,
    PATH,
    SUPPORTED_GENERATORS,
    DEFAULT_START_POINT,
    normalize_algorithm_name,
)
from algorithms.common import (
    coerce_maze,
    count_components,
    neighbors4,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze


class MazeGenerator:
    """Generate mazes with DFS or PRIM and remove walls from existing mazes."""

    GENERATORS = {
        "dfs": generate_dfs_maze,
        "prim": generate_prim_maze,
    }

    def __init__(self):
        self.algorithm_name = None
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, columns).
            start_point: [row, column] start coordinate, default [0, 0].
            seed: optional random seed.

        Returns:
            dict with success (bool), error (str or None), maze_matrix,
            start_point, end_point, generation_time and algorithm.
            On failure maze_matrix, start_point and end_point are None.
        """
        if start_point is None:
            start_point = list(DEFAULT_START_POINT)
        name = normalize_algorithm_name(algorithm, SUPPORTED_GENERATORS)
        if name is None:
            return self._failure(
                f"unsupported generation algorithm {algorithm!r}; "
                f"expected one of {SUPPORTED_GENERATORS}",
                algorithm,
            )
        try:
            result = self.GENERATORS[name](size, start_point, seed)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), name)
        except Exception as exc:  # defensive: never crash the caller
            return self._failure(f"unexpected generation error: {exc}", name)
        self.algorithm_name = name
        result["success"] = True
        result["error"] = None
        return result

    @staticmethod
    def _failure(message, algorithm):
        return {
            "success": False,
            "error": message,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": algorithm,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls while keeping all open cells connected.

        A wall is only removed if it touches at least one open cell, and the
        connectivity of the final maze is verified against the original one.
        Outer border walls are never removed.

        Args:
            maze_matrix: original maze matrix (values 0/1).
            wall_count: number of walls to try to remove (non-negative int).
            seed: optional random seed.

        Returns:
            numpy.ndarray (uint8) with the optimized maze.
            self.last_removed_count holds the number of walls actually removed.

        Raises:
            TypeError: if wall_count is not an integer.
            ValueError: if wall_count is negative or the maze is invalid.
        """
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, numbers.Integral):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        maze = coerce_maze(maze_matrix)
        work = maze.copy()
        rows, cols = work.shape
        shape = (rows, cols)
        before = count_components(work)

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if work[r, c] == WALL and any(
                    work[nr, nc] == PATH for nr, nc in neighbors4((r, c), shape)
                ):
                    candidates.append((r, c))

        rng = random.Random(seed)
        rng.shuffle(candidates)
        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            # Opening a wall next to an open cell never disconnects the region.
            if any(work[nr, nc] == PATH for nr, nc in neighbors4((r, c), shape)):
                work[r, c] = PATH
                removed += 1

        if count_components(work) > before:
            # Verification failed: return the original maze unchanged.
            self.last_removed_count = 0
            return maze.copy()
        self.last_removed_count = removed
        return work
