"""Maze generation facade with wall removal post-processing."""
import random
import time

import numpy as np

from algorithms import dfs_generator, prim_generator
from algorithms.common import count_components, open_neighbors, prepare_generation, to_maze_array

GENERATORS = {
    "dfs": dfs_generator.generate,
    "prim": prim_generator.generate,
}


class MazeGenerator:
    """Generates mazes and removes walls from existing mazes."""

    def __init__(self, seed=None):
        """Create a generator.

        Args:
            seed: Optional seed for reproducible mazes.
        """
        self._rng = random.Random(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, columns) matrix dimensions (minimum 3).
            start_point: [row, col] start; snapped to the nearest maze cell.
                Defaults to [0, 0].

        Returns:
            Dict with keys success, algorithm, maze_matrix, start_point,
            end_point, generation_time, size and error. On failure,
            success is False, maze_matrix is None and error describes the problem.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else algorithm
        try:
            if not isinstance(name, str):
                raise ValueError("algorithm must be a string")
            if name not in GENERATORS:
                raise ValueError(
                    f"unknown generation algorithm '{algorithm}'; "
                    f"choose from {sorted(GENERATORS)}"
                )
            rows, cols, start, end = prepare_generation(size, start_point)
            t0 = time.perf_counter()
            maze = GENERATORS[name](rows, cols, start, self._rng)
            elapsed = time.perf_counter() - t0
            return {
                "success": True,
                "algorithm": name,
                "maze_matrix": maze.astype(np.uint8),
                "start_point": [int(start[0]), int(start[1])],
                "end_point": [int(end[0]), int(end[1])],
                "generation_time": float(elapsed),
                "size": [rows, cols],
                "error": None,
            }
        except (ValueError, TypeError) as exc:
            return {
                "success": False,
                "algorithm": name,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "size": None,
                "error": str(exc),
            }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls while keeping the maze connected.

        A wall is only removed if it touches at least one open cell, and the
        final result is verified to not increase the number of open regions.
        Border walls are never removed. If fewer than wall_count removable
        walls exist, as many as possible are removed.

        Args:
            maze_matrix: Original maze matrix.
            wall_count: Number of walls to remove (non-negative int).

        Returns:
            numpy.ndarray (uint8) with the optimized maze.

        Raises:
            ValueError: On invalid matrix or wall_count.
        """
        arr = to_maze_array(maze_matrix)
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must not be negative")
        if not np.any(arr == 0):
            raise ValueError("maze has no open cells")

        rows, cols = arr.shape
        result = arr.copy()
        components_before = count_components(arr)
        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if result[r, c] == 1
        ]
        self._rng.shuffle(candidates)

        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            if next(open_neighbors(result, (r, c)), None) is None:
                continue
            result[r, c] = 0
            removed += 1

        if count_components(result) > components_before:
            result = arr.copy()
            removed = 0
        self.last_removed_count = removed
        return result
