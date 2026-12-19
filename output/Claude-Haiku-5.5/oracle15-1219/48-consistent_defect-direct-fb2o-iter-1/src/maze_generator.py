"""Maze generation facade: DFS/PRIM generation and wall removal."""

import random

import numpy as np

from algorithms import dfs_generator, prim_generator
from config import (
    DEFAULT_DFS_START,
    DEFAULT_PRIM_START,
    GENERATOR_ALGORITHMS,
    OPEN,
    WALL,
    normalize_algorithm_name,
)
from utils.grid import as_maze_array, count_components, parse_size, require_binary


class MazeGenerator:
    """Generates mazes and post-processes them by removing walls."""

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); negative or too small sizes are rejected.
            start_point: optional [row, col]; defaults depend on the algorithm.
            seed: optional random seed for reproducibility.

        Returns:
            dict with success, maze_matrix, start_point, end_point,
            generation_time, algorithm and size. On failure success is False
            and an error message is provided.
        """
        label = str(algorithm)
        try:
            name = normalize_algorithm_name(algorithm, GENERATOR_ALGORITHMS)
            rows, cols = parse_size(size)
            if name == "dfs":
                start = DEFAULT_DFS_START if start_point is None else start_point
                result = dfs_generator.generate((rows, cols), start, seed)
            else:
                start = DEFAULT_PRIM_START if start_point is None else start_point
                result = prim_generator.generate((rows, cols), start, seed)
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "algorithm": label,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
            }
        result["success"] = True
        result["algorithm"] = name
        result["size"] = [rows, cols]
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove walls lying between two adjacent open cells.

        Only walls whose two opposite neighbours (horizontally or vertically)
        are both open are candidates. Opening such a wall never disconnects
        the maze, and connectivity is verified after removal.

        Args:
            maze_matrix: 0/1 maze matrix (1 = wall).
            wall_count: number of walls to remove (removes fewer only if
                not enough candidate walls exist).
            seed: optional random seed.

        Returns:
            numpy.ndarray with the optimised maze.

        Raises:
            TypeError / ValueError for invalid inputs.
        """
        arr = as_maze_array(maze_matrix)
        require_binary(arr)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        result = arr.copy()
        rows, cols = arr.shape
        if rows < 3 or cols < 3 or wall_count == 0:
            return result

        horizontal = (arr[1:-1, :-2] == OPEN) & (arr[1:-1, 2:] == OPEN)
        vertical = (arr[:-2, 1:-1] == OPEN) & (arr[2:, 1:-1] == OPEN)
        candidate_mask = (arr[1:-1, 1:-1] == WALL) & (horizontal | vertical)
        candidates = np.argwhere(candidate_mask) + 1
        if len(candidates) == 0:
            return result

        rng = random.Random(seed)
        k = min(int(wall_count), len(candidates))
        chosen = rng.sample(range(len(candidates)), k)

        components_before = count_components(arr == OPEN)
        for idx in chosen:
            r, c = candidates[idx]
            result[r, c] = OPEN

        if count_components(result == OPEN) > components_before:
            # Should not happen; keep the original maze rather than break connectivity.
            return arr.copy()
        return result
