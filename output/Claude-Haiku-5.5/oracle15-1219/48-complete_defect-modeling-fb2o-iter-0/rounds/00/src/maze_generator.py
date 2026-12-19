"""Maze generation facade and wall-removal post-processing."""
import random
import time

import numpy as np

from algorithms.common import (
    MazeInputError,
    count_components,
    farthest_open_cell,
    open_neighbors,
    validate_grid,
    validate_size,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import PASSAGE, WALL


class MazeGenerator:
    """Generate mazes with DFS or Prim and optionally remove walls."""

    GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self):
        self.algorithm_name = None
        self.size = None
        self.wall_count = 0
        self.connectivity_verified = False

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) maze dimensions.
            start_point: [row, col] starting point (default [0, 0]).
            seed: Optional random seed.

        Returns:
            dict: Keys ``success``, ``error``, ``algorithm``, ``size``,
            ``maze_matrix`` (uint8 ndarray), ``start_point``, ``end_point``
            (both [row, col] lists) and ``generation_time`` (seconds).
            On failure ``success`` is False and ``error`` describes the problem.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        try:
            if key not in self.GENERATORS:
                raise MazeInputError(
                    f"unsupported algorithm {algorithm!r}; choose from dfs, prim"
                )
            rows, cols = validate_size(size)
            generator = self.GENERATORS[key]()
            began = time.perf_counter()
            maze = generator.generate((rows, cols), start_point, seed=seed)
            elapsed = time.perf_counter() - began
            start = generator.start_point
            end, _ = farthest_open_cell(maze, start)
            self.algorithm_name = key
            self.size = (rows, cols)
            return {
                "success": True,
                "error": None,
                "algorithm": key,
                "size": (rows, cols),
                "maze_matrix": maze,
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "generation_time": elapsed,
            }
        except (ValueError, TypeError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "algorithm": key,
                "size": None,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
            }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls while keeping open cells connected.

        A wall is only opened when it touches at least one open cell, so the
        number of connected regions never increases. The result is verified
        after removal.

        Args:
            maze_matrix: 2-D 0/1 maze.
            wall_count: Number of walls to remove (non-negative integer).
            seed: Optional random seed.

        Returns:
            numpy.ndarray: New uint8 maze with exactly ``wall_count`` walls removed.

        Raises:
            MazeInputError: For invalid input or if not enough walls can be removed.
        """
        grid = validate_grid(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise MazeInputError(f"wall_count must be an integer, got {wall_count!r}")
        count = int(wall_count)
        if count < 0:
            raise MazeInputError(f"wall_count must be non-negative, got {count}")

        rows, cols = grid.shape
        candidates = [
            (row, col)
            for row in range(1, rows - 1)
            for col in range(1, cols - 1)
            if grid[row, col] == WALL
        ]
        if count > len(candidates):
            raise MazeInputError(
                f"wall_count {count} exceeds the {len(candidates)} interior walls available"
            )

        before = count_components(grid)
        rng = random.Random(seed)
        pending = list(candidates)
        rng.shuffle(pending)
        result = grid.copy()
        removed = 0
        progress = True
        while removed < count and progress:
            progress = False
            remaining = []
            for cell in pending:
                if removed >= count:
                    break
                if next(open_neighbors(result, cell), None) is not None:
                    result[cell] = PASSAGE
                    removed += 1
                    progress = True
                else:
                    remaining.append(cell)
            pending = remaining

        if removed < count:
            raise MazeInputError(
                f"only {removed} walls could be removed without disconnecting the maze "
                f"(requested {count})"
            )

        actual_removed = int(np.count_nonzero(grid != result))
        if actual_removed != count:
            raise RuntimeError(
                f"wall removal verification failed: expected {count}, removed {actual_removed}"
            )
        after = count_components(result)
        self.connectivity_verified = after <= before
        if not self.connectivity_verified:
            raise RuntimeError("connectivity verification failed after wall removal")
        self.wall_count = count
        return result
