"""High-level maze generation API: generate mazes and remove walls."""

import time

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import DEFAULT_START_POINT, GENERATION_ALGORITHMS
from utils.grid import (
    bfs_distances,
    check_matrix,
    count_open_components,
    normalize_size,
    validate_start_in_size,
)


class MazeGenerator:
    """Generate perfect mazes with DFS or PRIM and post-process them."""

    def __init__(self):
        self._generators = {
            "dfs": generate_dfs_maze,
            "prim": generate_prim_maze,
        }

    @staticmethod
    def _error(algorithm, message):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "statistics": None,
        }

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: (rows, cols) matrix shape, or a single int for a square maze.
            start_point: [row, col] starting point (default [0, 0]).
            seed: Optional random seed for reproducibility.

        Returns:
            dict with keys success, error, algorithm, maze_matrix (uint8 ndarray),
            start_point, end_point (farthest reachable cell), generation_time
            and statistics. On failure maze_matrix is None and error describes why.
        """
        if start_point is None:
            start_point = list(DEFAULT_START_POINT)
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in GENERATION_ALGORITHMS:
            return self._error(
                algorithm,
                f"unsupported generation algorithm {algorithm!r}; "
                f"choose from {list(GENERATION_ALGORITHMS)}",
            )
        try:
            rows, cols = normalize_size(size)
            start = validate_start_in_size(start_point, rows, cols)
            rng = np.random.default_rng(seed)
            t0 = time.perf_counter()
            maze = self._generators[name]((rows, cols), start, rng)
            elapsed = time.perf_counter() - t0
            distances = bfs_distances(maze, start)
            end_flat = int(np.argmax(distances))
            end_r, end_c = divmod(end_flat, cols)
        except ValueError as exc:
            return self._error(name, str(exc))

        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": [int(start[0]), int(start[1])],
            "end_point": [int(end_r), int(end_c)],
            "generation_time": elapsed,
            "statistics": {
                "size": [rows, cols],
                "open_cells": int(np.count_nonzero(maze == 0)),
                "wall_cells": int(np.count_nonzero(maze == 1)),
                "generation_time": elapsed,
            },
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly open exactly min(wall_count, candidates) walls.

        Only interior walls that join two open cells along one axis are
        candidates; opening them can never disconnect the maze.

        Args:
            maze_matrix: 2D uint8-compatible matrix (0 path, 1 wall).
            wall_count: Number of walls to remove (non-negative int).
            seed: Optional random seed.

        Returns:
            New numpy.ndarray (uint8) with the selected walls turned into paths.

        Raises:
            ValueError: On invalid matrix or wall_count, or if connectivity
                would be broken (should never happen).
        """
        maze = check_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        rows, cols = maze.shape
        open_mask = maze == 0
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] != 1:
                    continue
                vertical = open_mask[r - 1, c] and open_mask[r + 1, c]
                horizontal = open_mask[r, c - 1] and open_mask[r, c + 1]
                if vertical or horizontal:
                    candidates.append((r, c))

        rng = np.random.default_rng(seed)
        order = rng.permutation(len(candidates))
        k = min(int(wall_count), len(candidates))

        result = maze.copy()
        before = count_open_components(maze)
        for idx in order[:k]:
            r, c = candidates[int(idx)]
            result[r, c] = 0
        after = count_open_components(result)
        if after > before:
            raise ValueError("wall removal would disconnect the maze")
        return result
