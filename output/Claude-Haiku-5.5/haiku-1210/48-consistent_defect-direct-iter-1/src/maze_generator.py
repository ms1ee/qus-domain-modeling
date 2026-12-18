"""Maze generation facade: DFS and PRIM generators, wall removal and timing."""

import random
import time

import numpy as np

from algorithms import dfs_generator, prim_generator
from algorithms.common import (
    check_maze_matrix,
    count_path_components,
    is_integer,
    lattice_end,
    normalize_point,
    normalize_size,
)
from config import DEFAULT_DFS_START, DEFAULT_PRIM_START, PATH, WALL


class MazeGenerator:
    """Generate mazes with DFS or PRIM and post-process them by removing walls."""

    def __init__(self):
        self._generators = {
            "dfs": (dfs_generator.generate_maze, DEFAULT_DFS_START),
            "prim": (prim_generator.generate_maze, DEFAULT_PRIM_START),
        }

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: optional [row, col]; defaults to [0, 0] for DFS and [1, 1] for PRIM.
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys success, algorithm, maze_matrix, start_point, end_point,
            generation_time (seconds) and error (None or message).
        """
        try:
            if not isinstance(algorithm, str):
                raise TypeError("algorithm must be a string: 'dfs' or 'prim'")
            name = algorithm.strip().lower()
            if name not in self._generators:
                raise ValueError(f"unsupported generation algorithm {algorithm!r}; use 'dfs' or 'prim'")
            func, default_start = self._generators[name]
            rows, cols = normalize_size(size)
            requested = list(default_start) if start_point is None else start_point
            start = normalize_point(requested, rows, cols, "start_point")
            rng = random.Random(seed)
            began = time.perf_counter()
            maze = func(rows, cols, start, rng)
            elapsed = time.perf_counter() - began
            end = lattice_end(start, rows, cols)
        except Exception as exc:  # noqa: BLE001 - convert every failure into a result dict
            return {
                "success": False,
                "algorithm": algorithm,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "error": str(exc),
            }
        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": start,
            "end_point": end,
            "generation_time": elapsed,
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove up to wall_count walls lying between two adjacent path cells.

        Walls are candidates when they are closed (1) and have path cells on
        opposite sides (vertically or horizontally). Exactly min(wall_count,
        number_of_candidates) walls are opened, so the removal count matches
        the request exactly. Connectivity is verified afterwards; if it were
        ever reduced, the original maze would be returned.

        Returns:
            numpy.ndarray with the same shape as the input and the removed walls set to 0.

        Raises:
            TypeError / ValueError with a descriptive message for invalid input.
        """
        maze = check_maze_matrix(maze_matrix)
        if not is_integer(wall_count) or wall_count < 0:
            raise ValueError("wall_count must be a non-negative integer")

        result = np.array(maze, copy=True)
        rows, cols = result.shape
        candidates = []
        for r in range(rows):
            for c in range(cols):
                if result[r, c] != WALL:
                    continue
                vertical = 0 < r < rows - 1 and result[r - 1, c] == PATH and result[r + 1, c] == PATH
                horizontal = 0 < c < cols - 1 and result[r, c - 1] == PATH and result[r, c + 1] == PATH
                if vertical or horizontal:
                    candidates.append((r, c))

        before = count_path_components(result)
        rng = random.Random(seed)
        k = min(int(wall_count), len(candidates))
        for r, c in rng.sample(candidates, k):
            result[r, c] = PATH
        after = count_path_components(result)
        if after > before:
            return np.array(maze, copy=True)  # connectivity safeguard
        return result
