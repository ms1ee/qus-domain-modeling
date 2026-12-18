"""Maze generation facade plus wall-removal post-processing."""
import random

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.grid_utils import coerce_maze_matrix, count_open_components
from algorithms.prim_generator import PrimGenerator
from config import Config

SUPPORTED_ALGORITHMS = ("dfs", "prim")


class MazeGenerator:
    """Generates mazes with DFS or PRIM and removes walls from existing mazes.

    Maze convention: 0 = path, 1 = wall.
    """

    def __init__(self, config=None, seed=None):
        self.config = config if config is not None else Config()
        if seed is None:
            seed = self.config.get("random_seed")
        self.seed = seed
        self.rng = random.Random(seed)

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) matrix dimensions.
            start_point: optional [row, col]. Defaults to [0,0] for DFS and
                [1,1] for PRIM (both snapped to the nearest cell).

        Returns:
            dict with success, error, maze_matrix, start_point, end_point,
            generation_time and algorithm.
        """
        name = str(algorithm).strip().lower() if algorithm is not None else ""
        if name not in SUPPORTED_ALGORITHMS:
            return self._failure(
                f"Unsupported generation algorithm {algorithm!r}; use 'dfs' or 'prim'.",
                None,
            )
        if start_point is None:
            start_point = self.config.get(f"{name}_default_start")
        try:
            if name == "dfs":
                generator = DFSGenerator(rng=self.rng)
            else:
                generator = PrimGenerator(rng=self.rng)
            result = generator.generate(size, start_point)
        except (ValueError, TypeError) as exc:
            return self._failure(str(exc), name)
        result["algorithm"] = name
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Remove a number of walls lying between two adjacent path cells.

        A wall is removable when it is not on the border and its two opposite
        neighbours (north/south or west/east) are both paths. Exactly
        min(wall_count, candidates) walls are removed, chosen at random.
        Connectivity is verified; if it would be broken the original matrix
        is returned unchanged.

        Returns:
            numpy.ndarray with the same dtype as the input, where removed walls
            changed from 1 to 0.
        """
        arr = coerce_maze_matrix(maze_matrix)
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(
            wall_count, (int, np.integer)
        ):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")
        if np.any((arr != 0) & (arr != 1)):
            raise ValueError("maze matrix must contain only 0 (path) and 1 (wall) values")

        open_mask = arr == 0
        walls = arr == 1
        vertical = np.zeros(arr.shape, dtype=bool)
        vertical[1:-1, :] = open_mask[:-2, :] & open_mask[2:, :]
        horizontal = np.zeros(arr.shape, dtype=bool)
        horizontal[:, 1:-1] = open_mask[:, :-2] & open_mask[:, 2:]
        candidates = np.argwhere(walls & (vertical | horizontal))

        result = arr.copy()
        if wall_count == 0 or len(candidates) == 0:
            return result

        count = min(int(wall_count), len(candidates))
        chosen = self.rng.sample(range(len(candidates)), count)
        components_before = count_open_components(open_mask)
        for idx in chosen:
            r, c = candidates[idx]
            result[r, c] = 0

        if count_open_components(result == 0) > components_before:
            return arr.copy()
        return result

    @staticmethod
    def _failure(message, algorithm):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
