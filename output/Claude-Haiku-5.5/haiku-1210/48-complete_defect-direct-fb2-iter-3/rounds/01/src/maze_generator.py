"""High-level maze generation interface and wall-removal post-processing."""

from __future__ import annotations

import random
from typing import Any, Dict, Optional, Sequence

import numpy as np

from algorithms.common import open_neighbors
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import OPEN_VALUE, WALL_VALUE
from maze_validator import MazeValidator


class MazeGenerator:
    """Generate mazes with DFS or Prim and post-process them."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self._validator = MazeValidator()
        self._generators = {"dfs": DFSGenerator(), "prim": PrimGenerator()}
        self.last_removed_count = 0

    def generate(self, algorithm: str, size: Any,
                 start_point: Optional[Sequence[int]] = (0, 0),
                 seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze with the chosen algorithm.

        Args:
            algorithm: ``"dfs"`` or ``"prim"``.
            size: Maze dimensions as an int or [rows, columns].
            start_point: Starting coordinate [row, column]; defaults to [0, 0].
            seed: Optional seed for a reproducible maze.

        Returns:
            Dictionary with ``success``, ``error``, ``maze_matrix`` (uint8
            ndarray of 0/1), ``start_point``, ``end_point``,
            ``generation_time`` and ``algorithm``. On failure ``success`` is
            False, ``maze_matrix`` is None and ``error`` describes the problem.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self._generators:
            return self._failure(
                f"unsupported generation algorithm {algorithm!r}; choose 'dfs' or 'prim'",
                algorithm,
            )
        rng = random.Random(seed) if seed is not None else self._rng
        try:
            result = self._generators[key].generate(size, start_point, rng)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), key)
        result.update({"success": True, "error": None, "algorithm": key})
        return result

    def remove_walls(self, maze_matrix: Any, wall_count: int) -> np.ndarray:
        """Randomly remove interior walls while keeping the maze connected.

        Each candidate wall is opened only if it touches an open cell, which
        keeps the open region connected; a final full connectivity check
        verifies the result. The number of removed walls is stored in
        ``last_removed_count``.

        Args:
            maze_matrix: Original maze (0 open, 1 wall).
            wall_count: Number of walls to attempt to remove.

        Returns:
            New uint8 maze matrix with walls removed (input is not modified).

        Raises:
            TypeError: If ``wall_count`` is not an integer.
            ValueError: If ``wall_count`` is negative, the matrix is invalid,
                or the maze is disconnected.
        """
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(
            wall_count, (int, np.integer)
        ):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        matrix, errors = self._validator.check_matrix(maze_matrix)
        if errors:
            raise ValueError("invalid maze matrix: " + "; ".join(errors))
        if not self._validator.is_connected(matrix):
            raise ValueError(
                "maze is disconnected or has no open cells; wall removal requires a connected maze"
            )

        result = matrix.copy()
        rows, cols = result.shape
        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if result[r, c] == WALL_VALUE
        ]
        self._rng.shuffle(candidates)
        target = min(int(wall_count), len(candidates))

        removed = 0
        for coord in candidates:
            if removed >= target:
                break
            result[coord[0], coord[1]] = OPEN_VALUE
            if open_neighbors(result, coord):
                removed += 1
            else:
                result[coord[0], coord[1]] = WALL_VALUE

        if not self._validator.is_connected(result):
            raise RuntimeError("internal error: wall removal broke maze connectivity")
        self.last_removed_count = removed
        return result

    @staticmethod
    def _failure(message: str, algorithm: Any) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
