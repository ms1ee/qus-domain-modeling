"""Maze generation facade with wall-removal post-processing.

Coordinate convention: all coordinates (start_point, end_point) are
[row, column] pairs in matrix space. The maze has shape (2*size+1, 2*size+1);
open cells live at odd indices. A start point given at an even index or on
the border is snapped to the nearest open cell position.
"""

from __future__ import annotations

import random
from time import perf_counter
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import bfs_distances, count_components, validate_maze_array, parse_coordinate
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator


class MazeGenerator:
    """Generates perfect mazes and removes walls from existing mazes."""

    ALGORITHMS = ("dfs", "prim")

    def __init__(self, default_seed: Optional[int] = None) -> None:
        self.default_seed = default_seed
        self.last_statistics: Optional[Dict[str, Any]] = None
        self.last_removed_count: int = 0

    @staticmethod
    def _snap(value: int, dim: int) -> int:
        """Snap a matrix index to an open-cell index (odd value)."""
        if value % 2 == 0:
            value = value + 1 if value + 1 < dim else value - 1
        return value

    def generate(self, algorithm: Any, size: Any, start_point: Any = None,
                 seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: number of cells per side (positive int); matrix side is 2*size+1.
            start_point: [row, column] in matrix space, default [0, 0].
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys maze_matrix (uint8 ndarray), start_point, end_point
            ([row, column] lists), generation_time, statistics, success, error.
        """
        result: Dict[str, Any] = {
            "success": False,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "statistics": None,
            "algorithm": None,
            "size": None,
            "error": None,
        }

        if not isinstance(algorithm, str) or algorithm.lower() not in self.ALGORITHMS:
            result["error"] = f"unsupported algorithm {algorithm!r}; choose from {self.ALGORITHMS}"
            return result
        alg = algorithm.lower()
        result["algorithm"] = alg

        if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            result["error"] = f"size must be a positive integer, got {size!r}"
            return result
        size = int(size)
        if size <= 0:
            result["error"] = f"size must be a positive integer, got {size}"
            return result
        result["size"] = size

        dim = 2 * size + 1
        if start_point is None:
            start_point = [0, 0]
        start, error = parse_coordinate(start_point, (dim, dim), "start_point")
        if error is not None:
            result["error"] = error
            return result
        s_row = self._snap(start[0], dim)
        s_col = self._snap(start[1], dim)
        cell = ((s_row - 1) // 2, (s_col - 1) // 2)

        rng = random.Random(seed if seed is not None else self.default_seed)
        try:
            t0 = perf_counter()
            if alg == "dfs":
                maze = DFSGenerator(size, cell, rng).generate()
            else:
                maze = PrimGenerator(size, cell, rng).generate()
            elapsed = perf_counter() - t0
        except Exception as exc:  # defensive: never crash the caller
            result["error"] = f"generation failed: {exc}"
            return result

        maze = np.asarray(maze, dtype=np.uint8)
        distances = bfs_distances(maze == 0, (s_row, s_col))
        end = max(distances, key=distances.get)

        result.update({
            "success": True,
            "maze_matrix": maze,
            "start_point": [s_row, s_col],
            "end_point": [int(end[0]), int(end[1])],
            "generation_time": elapsed,
        })
        result["statistics"] = {
            "generation_time": elapsed,
            "start_coordinate": [s_row, s_col],
            "end_coordinate": [int(end[0]), int(end[1])],
        }
        self.last_statistics = result["statistics"]
        return result

    def remove_walls(self, maze_matrix: Any, wall_count: Any,
                     seed: Optional[int] = None) -> np.ndarray:
        """Randomly remove interior walls (1 -> 0) from a maze.

        Exactly min(wall_count, available interior walls) walls are removed,
        so the result is within the ±1 tolerance of the request. Connectivity
        is verified after removal; if it were ever broken, the original maze
        is returned unchanged.

        Raises:
            ValueError: for invalid maze matrices or wall_count values.
        """
        error = validate_maze_array(maze_matrix)
        if error is not None:
            raise ValueError(error)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be a non-negative integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        original = np.asarray(maze_matrix).astype(np.uint8)
        rows, cols = original.shape
        rng = random.Random(seed if seed is not None else self.default_seed)
        candidates = [(r, c) for r in range(1, rows - 1) for c in range(1, cols - 1)
                      if original[r, c] == 1]
        rng.shuffle(candidates)
        target = min(int(wall_count), len(candidates))

        result = original.copy()
        for r, c in candidates[:target]:
            result[r, c] = 0

        before = count_components(original == 0)
        after = count_components(result == 0)
        if after > before:
            result = original.copy()
        self.last_removed_count = int(np.count_nonzero(original != result))
        return result
