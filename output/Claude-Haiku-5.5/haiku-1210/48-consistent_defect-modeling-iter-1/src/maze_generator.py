"""Maze generation facade with optional wall removal post-processing."""

from __future__ import annotations

import numbers
import random
import time
from typing import Any, Dict, Optional

import numpy as np

from algorithms.base_solver import count_open_components
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import DEFAULT_CONFIG

GENERATORS = {
    "dfs": DFSGenerator,
    "prim": PrimGenerator,
}


class MazeGenerator:
    """Generate mazes with DFS or PRIM and optionally remove walls."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self.last_connectivity_ok: Optional[bool] = None
        self.last_removed_count: int = 0
        self._rng = random.Random(seed)

    def generate(
        self,
        algorithm,
        size,
        start_point=None,
        seed: Optional[int] = None,
        wall_count: int = 0,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: matrix side length (>= 3).
            start_point: [row, column] start; defaults depend on algorithm.
            seed: optional random seed for this call.
            wall_count: number of walls to remove after generation.

        Returns:
            dict with keys maze_matrix, start_point, end_point,
            generation_time, algorithm and error. On failure maze_matrix,
            start_point and end_point are None and error holds the message.
        """
        result: Dict[str, Any] = {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "error": None,
        }
        key = str(algorithm).strip().lower() if isinstance(algorithm, str) else ""
        if key not in GENERATORS:
            result["error"] = f"Unsupported generation algorithm {algorithm!r}; use 'dfs' or 'prim'"
            return result

        if start_point is None:
            start_point = (
                DEFAULT_CONFIG.dfs_default_start_point
                if key == "dfs"
                else DEFAULT_CONFIG.prim_default_start_point
            )
        rng_seed = seed if seed is not None else self.seed

        try:
            generator = GENERATORS[key](size, start_point, seed=rng_seed)
            began = time.perf_counter()
            maze = generator.generate()
            elapsed = time.perf_counter() - began
            if wall_count:
                maze = self.remove_walls(maze, wall_count)
        except (ValueError, TypeError) as exc:
            result["error"] = str(exc)
            return result

        result.update(
            {
                "maze_matrix": maze,
                "start_point": list(generator.start_point),
                "end_point": list(generator.end_point),
                "generation_time": elapsed,
                "algorithm": generator.ALGORITHM_NAME,
            }
        )
        return result

    def remove_walls(self, maze_matrix, wall_count) -> np.ndarray:
        """Remove ``wall_count`` walls that lie between two adjacent passages.

        A wall cell (1) is eligible when it has passages on both sides along
        one axis; removing it changes 1 to 0. Border cells are never removed.
        The removal count is exact (within the ±1 tolerance of the PRD) and
        connectivity is verified by comparing component counts before and after.

        Raises:
            ValueError: for invalid matrices or wall counts.
        """
        if not isinstance(maze_matrix, np.ndarray):
            raise ValueError("maze_matrix must be a numpy.ndarray")
        if maze_matrix.ndim != 2 or maze_matrix.size == 0:
            raise ValueError("maze_matrix must be a non-empty 2-dimensional matrix")
        if isinstance(wall_count, bool) or not isinstance(wall_count, numbers.Integral):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        result = maze_matrix.copy()
        rows, cols = result.shape
        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if result[row, col] == 0:
                    continue
                vertical = result[row - 1, col] == 0 and result[row + 1, col] == 0
                horizontal = result[row, col - 1] == 0 and result[row, col + 1] == 0
                if vertical or horizontal:
                    candidates.append((row, col))

        before = count_open_components(result == 0)
        self._rng.shuffle(candidates)
        removed = candidates[: int(wall_count)]
        for row, col in removed:
            result[row, col] = 0
        after = count_open_components(result == 0)

        self.last_removed_count = len(removed)
        self.last_connectivity_ok = after <= before
        return result
