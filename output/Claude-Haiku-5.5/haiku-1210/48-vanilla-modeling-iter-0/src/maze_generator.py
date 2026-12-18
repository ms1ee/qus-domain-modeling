"""Maze generation facade and post-processing (wall removal)."""

import random
import time

import numpy as np

from algorithms.common import (end_point_for, ensure_maze_matrix, normalize_algorithm_name,
                               open_neighbors, snap_start_point, to_open_map,
                               validate_size, count_components)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Configuration


class MazeGenerator:
    """Generates mazes with DFS or PRIM and removes walls from existing mazes."""

    SUPPORTED_ALGORITHMS = ("dfs", "prim")
    GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, config=None):
        self.config = config if config is not None else Configuration()
        self.algorithm_name = None
        self.size = None
        self.maze_map = None
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: maze dimension (size x size).
            start_point: [row, column] start; defaults to configuration (usually [0, 0]).
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys: success, error, maze_matrix, start_point, end_point,
            generation_time, algorithm_name, size.
        """
        try:
            name = normalize_algorithm_name(algorithm, self.SUPPORTED_ALGORITHMS)
            size = validate_size(size)
            if start_point is None:
                start_point = self.config.default_start_point
            start = snap_start_point(start_point, size)
            rng = random.Random(seed)
            generator = self.GENERATORS[name]()
            began = time.perf_counter()
            matrix = generator.generate(size, start, rng)
            elapsed = time.perf_counter() - began
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "algorithm_name": algorithm,
                "size": None,
            }

        self.algorithm_name = name
        self.size = size
        self.maze_map = matrix
        return {
            "success": True,
            "error": None,
            "maze_matrix": matrix,
            "start_point": list(start),
            "end_point": end_point_for(size),
            "generation_time": float(elapsed),
            "algorithm_name": name,
            "size": size,
        }

    def remove_walls(self, maze_matrix, wall_count, rng=None):
        """Randomly open a number of interior walls and return the new maze matrix.

        Only walls adjacent to an open path are removed, so removal never
        disconnects the maze. The number removed equals wall_count, or fewer
        if not enough eligible walls exist.

        Raises:
            TypeError: if wall_count is not an integer or the matrix has a wrong type.
            ValueError: if wall_count is negative or the matrix is invalid.
        """
        grid = ensure_maze_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        rng = rng if rng is not None else random.Random()
        rows, cols = grid.shape
        open_map = to_open_map(grid)

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if grid[r, c] == 1 and next(open_neighbors(open_map, r, c), None) is not None:
                    candidates.append((r, c))

        rng.shuffle(candidates)
        selected = candidates[:int(wall_count)]
        before = count_components(open_map)

        result = grid.copy()
        for r, c in selected:
            result[r, c] = 0

        after = count_components(to_open_map(result))
        if after > before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")

        removed_ok = all(result[r, c] == 0 and grid[r, c] == 1 for r, c in selected)
        if not removed_ok:
            raise RuntimeError("wall removal verification failed")

        self.last_removed_count = len(selected)
        return result
