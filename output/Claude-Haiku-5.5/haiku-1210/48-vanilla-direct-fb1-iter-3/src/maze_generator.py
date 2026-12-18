"""Maze generation facade and wall-removal post-processing."""
from __future__ import annotations

import random
import time
from typing import Any, Dict, Optional, Tuple

import numpy as np

from algorithms import dfs_generator, prim_generator
from algorithms.common import (
    Cell,
    count_open_neighbors,
    count_open_regions,
    find_farthest_cell,
    snap_to_cell,
    to_cell,
)
from config import DEFAULT_MAZE_ALGORITHM, DEFAULT_START_POINT, MAX_MAZE_SIZE, MIN_MAZE_SIZE
from maze_validator import MazeValidator

ALGORITHM_MODULES = {
    "dfs": dfs_generator,
    "prim": prim_generator,
}


class MazeGenerator:
    """Generates mazes with DFS or Prim and removes walls from existing mazes."""

    SUPPORTED_ALGORITHMS = tuple(ALGORITHM_MODULES.keys())

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self._validator = MazeValidator()

    def generate(self, algorithm: Any, size: Any, start_point: Any = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int, or (rows, cols) pair; the matrix shape equals size.
            start_point: [row, col] starting point in matrix coordinates; default [0, 0].
                If it lies on a wall position it is moved to the nearest cell.

        Returns:
            dict with keys: success, algorithm, maze_matrix (uint8 ndarray or None),
            start_point, end_point ([row, col] lists or None), generation_time
            (seconds), shape, error (str or None).
        """
        result: Dict[str, Any] = {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "shape": None,
            "error": None,
        }
        try:
            name = self._normalize_algorithm(algorithm)
            shape = self._normalize_size(size)
            start = self._resolve_start(start_point, shape)
        except ValueError as exc:
            result["error"] = str(exc)
            return result

        result["algorithm"] = name
        began = time.perf_counter()
        maze = ALGORITHM_MODULES[name].generate_maze(shape, start, self._rng)
        elapsed = time.perf_counter() - began
        end = find_farthest_cell(maze, start)
        result.update(
            {
                "success": True,
                "maze_matrix": maze,
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "generation_time": elapsed,
                "shape": list(shape),
            }
        )
        return result

    def remove_walls(self, maze_matrix: np.ndarray, wall_count: int) -> np.ndarray:
        """Randomly open up to wall_count interior walls.

        Only walls touching at least one open cell are candidates, so no new
        isolated region is created; the connectivity of the open regions is
        verified after removal. Raises ValueError/TypeError with a clear message
        for invalid input.

        Returns:
            New uint8 maze matrix with the selected walls changed from 1 to 0.
        """
        errors = self._validator.check_matrix_format(maze_matrix)
        if errors:
            raise ValueError("invalid maze matrix: " + "; ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must not be negative, got {wall_count}")

        maze = maze_matrix.copy()
        h, w = maze.shape
        regions_before = count_open_regions(maze)

        candidates = []
        for r in range(1, h - 1):
            for c in range(1, w - 1):
                if maze[r, c] == 1 and count_open_neighbors(maze, (r, c)) > 0:
                    candidates.append((r, c))
        self._rng.shuffle(candidates)

        for r, c in candidates[: int(wall_count)]:
            maze[r, c] = 0

        regions_after = count_open_regions(maze)
        if regions_after > regions_before:
            raise RuntimeError("connectivity verification failed after wall removal")
        return maze

    @staticmethod
    def _normalize_algorithm(algorithm: Any) -> str:
        if not isinstance(algorithm, str):
            raise ValueError(f"algorithm must be a string, got {type(algorithm).__name__}")
        name = algorithm.strip().lower()
        if name not in ALGORITHM_MODULES:
            raise ValueError(
                f"unsupported maze generation algorithm '{algorithm}'; choose from dfs, prim"
            )
        return name

    @staticmethod
    def _normalize_size(size: Any) -> Tuple[int, int]:
        if isinstance(size, bool):
            raise ValueError("maze size must be an integer or a (rows, cols) pair")
        if isinstance(size, (int, np.integer)):
            dims = (int(size), int(size))
        else:
            try:
                seq = list(size)
            except TypeError:
                raise ValueError("maze size must be an integer or a (rows, cols) pair") from None
            if len(seq) != 2 or any(
                isinstance(v, bool) or not isinstance(v, (int, np.integer)) for v in seq
            ):
                raise ValueError("maze size must be an integer or a (rows, cols) pair")
            dims = (int(seq[0]), int(seq[1]))

        for dim in dims:
            if dim < 0:
                raise ValueError(f"maze size must not be negative, got {dim}")
            if dim < MIN_MAZE_SIZE:
                raise ValueError(f"maze size must be at least {MIN_MAZE_SIZE}, got {dim}")
            if dim > MAX_MAZE_SIZE:
                raise ValueError(f"maze size must not exceed {MAX_MAZE_SIZE}, got {dim}")
        return dims

    @staticmethod
    def _resolve_start(start_point: Any, shape: Tuple[int, int]) -> Cell:
        if start_point is None:
            start_point = list(DEFAULT_START_POINT)
        cell = to_cell(start_point)
        if cell is None:
            raise ValueError("start_point must be a [row, column] pair of integers")
        r, c = cell
        h, w = shape
        if not (0 <= r < h and 0 <= c < w):
            raise ValueError(f"start_point {list(cell)} is out of bounds for maze shape {(h, w)}")
        return snap_to_cell(cell, shape)
