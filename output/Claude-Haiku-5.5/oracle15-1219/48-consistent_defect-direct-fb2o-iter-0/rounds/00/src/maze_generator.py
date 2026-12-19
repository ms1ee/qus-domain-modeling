"""Maze generation facade and post-processing (wall removal)."""

import random

import numpy as np

from algorithms.common import (
    count_components,
    is_int_like,
    normalize_algorithm_name,
    validate_maze_matrix,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import DFS_DEFAULT_START, MAZE_WALL_VALUE, PRIM_DEFAULT_START, SUPPORTED_GENERATORS


class MazeGenerator:
    """Generate mazes with DFS or Prim and post-process them."""

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: [row, col]; defaults to [0, 0] for DFS and [1, 1] for PRIM.
            seed: optional random seed.

        Returns:
            dict with success, error, algorithm, maze_matrix, start_point, end_point
            and generation_time. On failure maze_matrix and points are None.
        """
        try:
            key = normalize_algorithm_name(algorithm, SUPPORTED_GENERATORS)
            if key == "dfs":
                start = DFS_DEFAULT_START if start_point is None else start_point
                result = generate_dfs_maze(size, start, seed)
            else:
                start = PRIM_DEFAULT_START if start_point is None else start_point
                result = generate_prim_maze(size, start, seed)
        except (ValueError, TypeError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "algorithm": str(algorithm),
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
            }
        result.update(success=True, error=None, algorithm=key)
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly open walls that lie between two adjacent passable cells.

        Removes exactly min(wall_count, number_of_candidate_walls) walls, so the
        removed count is never more than the request. Opening such walls never
        disconnects the maze. The input matrix is not modified.

        Returns:
            numpy.ndarray with the same shape and dtype as the input.

        Raises:
            ValueError for invalid matrices or a negative/non-integer wall_count.
        """
        grid = validate_maze_matrix(maze_matrix)
        if not is_int_like(wall_count) or wall_count < 0:
            raise ValueError("wall_count must be a non-negative integer.")

        rng = random.Random(seed)
        result = np.array(grid, copy=True)
        rows, cols = result.shape

        candidates = []
        for i in range(1, rows - 1):
            for j in range(1, cols - 1):
                if result[i, j] != MAZE_WALL_VALUE:
                    continue
                vertical = result[i - 1, j] == 0 and result[i + 1, j] == 0
                horizontal = result[i, j - 1] == 0 and result[i, j + 1] == 0
                if vertical or horizontal:
                    candidates.append((i, j))

        count = min(int(wall_count), len(candidates))
        for i, j in rng.sample(candidates, count):
            result[i, j] = 0

        if count_components(result) > count_components(grid):
            raise RuntimeError("Wall removal unexpectedly disconnected the maze.")
        return result
