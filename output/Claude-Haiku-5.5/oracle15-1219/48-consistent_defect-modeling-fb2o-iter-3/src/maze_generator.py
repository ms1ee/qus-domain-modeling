"""Maze generation facade: DFS/PRIM generation, wall removal and endpoints."""

from __future__ import annotations

import numbers
import random
import time

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    WALL_VALUE,
    bfs_distances,
    count_components,
    ensure_maze,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import SUPPORTED_GENERATORS, Config


class MazeGenerator:
    """Generate mazes, post-process them by removing walls, and pick endpoints."""

    def __init__(self, seed=None):
        self.config = Config()
        self.rng = random.Random(seed)
        self.last_result = None

    def generate(self, algorithm, size, start_point=None, wall_count=0, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: (rows, cols) pair, or a single integer for a square maze.
            start_point: [row, col] starting position (defaults per algorithm).
            wall_count: optional number of walls to remove after generation.
            seed: optional random seed for reproducibility.

        Returns a dict with keys: success, maze_matrix, start_point, end_point,
        generation_time, algorithm, size, error.
        """
        try:
            algo = self._normalize_algorithm(algorithm)
            rows, cols = self._normalize_size(size)
            rng = random.Random(seed) if seed is not None else self.rng
            if algo == "dfs":
                generator = DFSGenerator(rng)
                start = self.config.default_start_dfs if start_point is None else start_point
            else:
                generator = PrimGenerator(rng)
                start = self.config.default_start_prim if start_point is None else start_point

            began = time.perf_counter()
            maze, actual_start = generator.generate((rows, cols), start)
            generation_time = time.perf_counter() - began

            if wall_count:
                maze = self.remove_walls(maze, wall_count)

            end_cell = self._farthest_cell(maze, actual_start)
            result = {
                "success": True,
                "algorithm": algo,
                "maze_matrix": maze,
                "start_point": [int(actual_start[0]), int(actual_start[1])],
                "end_point": [int(end_cell[0]), int(end_cell[1])],
                "generation_time": float(generation_time),
                "size": (rows, cols),
                "error": None,
            }
        except (ValueError, TypeError) as exc:
            result = {
                "success": False,
                "algorithm": algorithm,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "size": size,
                "error": str(exc),
            }
        self.last_result = result
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Remove about wall_count walls lying between two adjacent path cells.

        Paths are 0 and walls are 1; removing a wall sets it to 0 (PRD 2.1).
        Returns a copy of the maze. If fewer candidate walls exist, all
        candidates are removed. Raises ValueError for invalid inputs.
        """
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, numbers.Integral):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        maze = ensure_maze(maze_matrix)
        result = maze.copy()
        rows, cols = result.shape

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if result[row, col] != WALL_VALUE:
                    continue
                vertical = result[row - 1, col] == PATH_VALUE and result[row + 1, col] == PATH_VALUE
                horizontal = result[row, col - 1] == PATH_VALUE and result[row, col + 1] == PATH_VALUE
                if vertical or horizontal:
                    candidates.append((row, col))

        count = min(int(wall_count), len(candidates))
        chosen = self.rng.sample(candidates, count) if count else []

        components_before = count_components(result)
        for row, col in chosen:
            result[row, col] = PATH_VALUE
        components_after = count_components(result)
        if components_after > components_before:
            # Opening walls can never disconnect cells; fall back defensively.
            return maze.copy()
        return result

    @staticmethod
    def _farthest_cell(maze, start):
        dist, order = bfs_distances(maze, (int(start[0]), int(start[1])))
        return max(order, key=lambda cell: dist[cell])

    @staticmethod
    def _normalize_algorithm(algorithm):
        if not isinstance(algorithm, str):
            raise ValueError("algorithm must be a string: 'dfs' or 'prim'")
        key = algorithm.strip().lower()
        if key not in SUPPORTED_GENERATORS:
            raise ValueError(
                f"unsupported generation algorithm {algorithm!r}; choose from {SUPPORTED_GENERATORS}"
            )
        return key

    @staticmethod
    def _normalize_size(size):
        if isinstance(size, (bool, np.bool_)):
            raise ValueError("size must be an integer or a (rows, cols) pair")
        if isinstance(size, numbers.Integral):
            dims = [int(size), int(size)]
        else:
            if isinstance(size, (str, bytes)) or not hasattr(size, "__len__") or len(size) != 2:
                raise ValueError("size must be an integer or a (rows, cols) pair")
            dims = []
            for value in size:
                if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Integral):
                    raise ValueError(f"size values must be integers, got {value!r}")
                dims.append(int(value))
        if any(d <= 0 for d in dims):
            raise ValueError(f"maze size must be positive, got {tuple(dims)}")
        return dims[0], dims[1]
