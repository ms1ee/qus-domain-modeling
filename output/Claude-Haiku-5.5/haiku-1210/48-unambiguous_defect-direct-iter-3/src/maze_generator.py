"""High-level maze generation and wall-removal API."""

import random

import numpy as np

from algorithms.dfs_generator import dfs_generate
from algorithms.grid_utils import (
    PATH_VALUE,
    WALL_VALUE,
    count_open_components,
    ensure_binary,
    iter_neighbors,
    validate_maze_matrix,
)
from algorithms.prim_generator import prim_generate

GENERATORS = {"dfs": dfs_generate, "prim": prim_generate}


def _generation_error(algorithm, message):
    return {
        "success": False,
        "error": message,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
        "algorithm": algorithm,
    }


class MazeGenerator:
    """Facade for maze generation and post-processing."""

    def generate(self, algorithm, size, start_point=(0, 0), seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim" (case-insensitive).
            size: int or (rows, cols); must be positive and at least 3.
            start_point: [row, col] start; snapped to the nearest passage cell.
            seed: optional random seed.

        Returns:
            dict with success, error, maze_matrix, start_point, end_point,
            generation_time and algorithm. On failure maze_matrix is None and
            error describes the problem.
        """
        name = str(algorithm).strip().lower() if algorithm is not None else ""
        if name not in GENERATORS:
            return _generation_error(
                algorithm, f"unsupported generation algorithm {algorithm!r}; choose 'dfs' or 'prim'"
            )
        try:
            result = GENERATORS[name](size, start_point, seed)
        except (TypeError, ValueError) as exc:
            return _generation_error(name, str(exc))
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly open interior walls that connect at least two passages.

        Removing walls never disconnects passage cells; connectivity is
        re-verified after removal and the number of removed walls is checked.

        Args:
            maze_matrix: 2-D 0/1 maze matrix (not modified).
            wall_count: number of walls to remove (capped by removable candidates).
            seed: optional random seed.

        Returns:
            numpy.ndarray (uint8) optimized maze matrix.

        Raises:
            TypeError / ValueError for invalid input, RuntimeError if verification fails.
        """
        grid = validate_maze_matrix(maze_matrix)
        ensure_binary(grid)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        result = grid.astype(np.uint8).copy()
        rows, cols = result.shape
        components_before = count_open_components(result)
        walls_before = int(np.count_nonzero(result == WALL_VALUE))

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if result[row, col] == WALL_VALUE:
                    open_neighbors = sum(
                        1 for neighbor in iter_neighbors(result.shape, (row, col))
                        if result[neighbor] == PATH_VALUE
                    )
                    if open_neighbors >= 2:
                        candidates.append((row, col))

        k = min(int(wall_count), len(candidates))
        if wall_count > 0 and k == 0:
            raise ValueError("no removable interior walls found in this maze")
        rng = random.Random(seed)
        for row, col in rng.sample(candidates, k):
            result[row, col] = PATH_VALUE

        walls_after = int(np.count_nonzero(result == WALL_VALUE))
        removed = walls_before - walls_after
        if removed != k:
            raise RuntimeError(f"wall removal verification failed: expected {k}, removed {removed}")
        if components_before == 1 and count_open_components(result) != 1:
            raise RuntimeError("wall removal broke maze connectivity")
        return result
