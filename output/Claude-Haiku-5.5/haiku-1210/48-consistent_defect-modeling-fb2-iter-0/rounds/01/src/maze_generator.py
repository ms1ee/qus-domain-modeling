"""Maze generation facade plus post-processing (wall removal)."""

from __future__ import annotations

import random
import time
from typing import Any, Dict, Optional

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.grid_utils import (
    count_components,
    check_point_in_bounds,
    default_end_point,
    normalize_size,
    parse_point,
    snap_to_cell,
    to_maze_array,
    validate_binary_matrix,
)
from algorithms.prim_generator import PrimGenerator
from config import Config


class MazeGenerator:
    """Generates mazes with DFS or PRIM and removes walls from existing mazes.

    Generation returns a dictionary; invalid input yields success=False with an
    error message instead of raising.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self._rng = random.Random(seed)

    def generate(self, algorithm: str, size: Any, start_point: Any = None,
                 seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); each dimension must be at least 3.
            start_point: [row, column]; defaults to [0, 0] for DFS and [1, 1] for PRIM.
                It is snapped to the nearest lattice cell, and the snapped value is returned.
            seed: optional random seed for this call.

        Returns:
            Dict with keys success, algorithm, maze_matrix, start_point, end_point,
            size, generation_time and error.
        """
        try:
            name = self._normalize_algorithm(algorithm)
            rows, cols = normalize_size(size)
            if start_point is None:
                start_point = Config.default_start_points[name]
            start = parse_point(start_point, "start_point")
            check_point_in_bounds(start, (rows, cols), "start_point")
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        try:
            rng = random.Random(seed) if seed is not None else self._rng
            snapped = snap_to_cell(start, (rows, cols))
            end = default_end_point((rows, cols))
            t0 = time.perf_counter()
            if name == "dfs":
                maze = DFSGenerator().generate((rows, cols), snapped, rng)
            else:
                maze = PrimGenerator().generate((rows, cols), snapped, rng)
            elapsed = time.perf_counter() - t0
        except Exception as exc:  # pragma: no cover - defensive
            return self._failure(f"maze generation failed: {exc}")

        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": snapped,
            "end_point": end,
            "size": [rows, cols],
            "generation_time": float(elapsed),
            "error": None,
        }

    def remove_walls(self, maze_matrix: Any, wall_count: int, seed: Optional[int] = None) -> np.ndarray:
        """Remove up to wall_count walls that lie between two adjacent path cells.

        A wall is a candidate when it is interior and has open cells on both
        opposite sides (horizontally or vertically). Removed walls change from
        1 to 0. Connectivity is verified after removal; if it were ever reduced,
        the original matrix would be returned.

        Raises:
            TypeError / ValueError: for invalid matrices or wall counts.
        """
        arr = to_maze_array(maze_matrix)
        validate_binary_matrix(arr)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        result = arr.copy()
        if wall_count == 0 or arr.shape[0] < 3 or arr.shape[1] < 3:
            return result

        horizontal = (arr[1:-1, :-2] == 0) & (arr[1:-1, 2:] == 0)
        vertical = (arr[:-2, 1:-1] == 0) & (arr[2:, 1:-1] == 0)
        mask = (arr[1:-1, 1:-1] == 1) & (horizontal | vertical)
        candidates = [(int(p[0]) + 1, int(p[1]) + 1) for p in np.argwhere(mask)]

        k = min(int(wall_count), len(candidates))
        rng = random.Random(seed) if seed is not None else self._rng
        chosen = rng.sample(candidates, k)
        before = count_components(arr)
        for r, c in chosen:
            result[r, c] = 0
        after = count_components(result)
        if after > before:
            return arr.copy()
        return result

    @staticmethod
    def _normalize_algorithm(algorithm: Any) -> str:
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string: 'dfs' or 'prim'")
        key = algorithm.strip().lower()
        if key not in MazeGenerator.SUPPORTED_ALGORITHMS:
            raise ValueError(f"unsupported generation algorithm '{algorithm}'; choose 'dfs' or 'prim'")
        return key

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "size": None,
            "generation_time": 0.0,
            "error": message,
        }
