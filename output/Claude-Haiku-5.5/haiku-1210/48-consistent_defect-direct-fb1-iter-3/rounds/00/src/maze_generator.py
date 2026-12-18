"""Maze generation facade: generation algorithms and wall-removal post-processing."""

import random

import numpy as np

from algorithms.common import as_maze_array, count_open_components, is_integer
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze


def _find_removable_walls(maze):
    """Return [row, col] positions of 0-cells lying between two open cells (horizontally or vertically)."""
    rows, cols = maze.shape
    if rows < 3 or cols < 3:
        return []
    open_mask = maze != 0
    horizontal = open_mask[1:-1, :-2] & open_mask[1:-1, 2:]
    vertical = open_mask[:-2, 1:-1] & open_mask[2:, 1:-1]
    wall = ~open_mask[1:-1, 1:-1]
    rs, cs = np.nonzero(wall & (horizontal | vertical))
    return [(int(r) + 1, int(c) + 1) for r, c in zip(rs, cs)]


class MazeGenerator:
    """Generates mazes with DFS or Prim and post-processes them by removing walls."""

    ALGORITHMS = ("dfs", "prim")

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: optional [row, col] start; defaults are [0, 0] (DFS) and [1, 1] (Prim).
            seed: optional random seed.

        Returns:
            dict with success, error, maze_matrix, start_point, end_point,
            generation_time (seconds) and algorithm. On failure maze_matrix is None
            and error describes the problem.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        try:
            if name is None:
                raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
            if name not in self.ALGORITHMS:
                raise ValueError(f"unsupported generation algorithm '{algorithm}'; choose from dfs, prim")
            if name == "dfs":
                raw = generate_dfs_maze(size, start_point, seed)
            else:
                raw = generate_prim_maze(size, start_point, seed)
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "algorithm": name,
            }

        return {
            "success": True,
            "error": None,
            "maze_matrix": raw["maze_matrix"],
            "start_point": raw["start_point"],
            "end_point": raw["end_point"],
            "generation_time": raw["generation_time"],
            "algorithm": name,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly open a number of walls that lie between two adjacent path cells.

        Opening a wall sets its value to 1 (path). The number of opened walls equals
        wall_count, or the number of available candidates if that is smaller.
        Connectivity is verified: if the number of connected path regions would
        increase, the original maze is returned unchanged.

        Args:
            maze_matrix: 2-D numeric maze (1 = path, 0 = wall).
            wall_count: non-negative integer number of walls to remove.
            seed: optional random seed.

        Returns:
            numpy.ndarray with the same shape and dtype as the input.

        Raises:
            TypeError / ValueError with a descriptive message for invalid input.
        """
        maze = as_maze_array(maze_matrix)
        if not is_integer(wall_count):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        original = maze.copy()
        candidates = _find_removable_walls(original)
        count = min(int(wall_count), len(candidates))
        rng = random.Random(seed)
        chosen = rng.sample(candidates, count) if count > 0 else []

        result = original.copy()
        for r, c in chosen:
            result[r, c] = 1

        if count_open_components(result) > count_open_components(original):
            return original  # verification failed: keep connectivity unchanged
        return result
