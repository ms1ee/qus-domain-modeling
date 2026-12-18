"""Maze generation facade and post-processing (wall removal)."""

import random
import time
from typing import Any, Dict, Optional, Tuple

import numpy as np

from algorithms.common import (
    check_maze,
    count_open_components,
    to_point,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze


class MazeGenerator:
    """Generate perfect mazes and optionally remove walls to create loops."""

    SUPPORTED_ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or [rows, cols]. Both dimensions must be >= 3.
            start_point: [row, col] start coordinate, default [0, 0]. Coordinates
                are snapped to the logical cell that contains them.

        Returns a dict with keys ``success``, ``error``, ``algorithm``,
        ``maze_matrix`` (uint8 ndarray of 0/1), ``start_point``, ``end_point``,
        ``size`` and ``generation_time`` (seconds). On invalid input
        ``success`` is False, ``maze_matrix`` is None and ``error`` describes the problem.
        """
        begin = time.perf_counter()
        try:
            key = self._normalize_algorithm(algorithm)
            rows, cols = self._normalize_size(size)
            start = start_point if start_point is not None else [0, 0]
            if key == "dfs":
                maze, start_cell, end_cell = generate_dfs_maze(rows, cols, start, self._rng)
            else:
                maze, start_cell, end_cell = generate_prim_maze(rows, cols, start, self._rng)
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "algorithm": algorithm,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "size": None,
                "generation_time": 0.0,
            }
        elapsed = time.perf_counter() - begin
        return {
            "success": True,
            "error": None,
            "algorithm": key,
            "maze_matrix": maze,
            "start_point": [int(start_cell[0]), int(start_cell[1])],
            "end_point": [int(end_cell[0]), int(end_cell[1])],
            "size": [rows, cols],
            "generation_time": float(elapsed),
        }

    def remove_walls(self, maze_matrix, wall_count: int) -> np.ndarray:
        """Remove up to ``wall_count`` walls at random, keeping the maze connected.

        Only walls adjacent to an existing path cell are opened, so no region
        is cut off. The original matrix is not modified. The number of removed
        walls is stored in ``self.last_removed_count``.

        Raises:
            TypeError / ValueError for an invalid maze matrix or wall_count.
        """
        check_maze(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        rows, cols = maze.shape
        components_before = count_open_components(maze)

        remaining = [(r, c) for r in range(rows) for c in range(cols) if maze[r, c] == 1]
        self._rng.shuffle(remaining)
        removed = 0
        progress = True
        while removed < wall_count and progress and remaining:
            progress = False
            deferred = []
            for r, c in remaining:
                if removed >= wall_count:
                    break
                if self._has_open_neighbor(maze, r, c):
                    maze[r, c] = 0
                    removed += 1
                    progress = True
                else:
                    deferred.append((r, c))
            remaining = deferred

        components_after = count_open_components(maze)
        if components_before == 1 and components_after != 1:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")
        self.last_removed_count = removed
        return maze

    @staticmethod
    def _has_open_neighbor(maze: np.ndarray, r: int, c: int) -> bool:
        rows, cols = maze.shape
        for n_r, n_c in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if 0 <= n_r < rows and 0 <= n_c < cols and maze[n_r, n_c] == 0:
                return True
        return False

    def _normalize_algorithm(self, algorithm) -> str:
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string")
        key = algorithm.strip().lower()
        if key not in self.SUPPORTED_ALGORITHMS:
            raise ValueError(
                f"unsupported generation algorithm '{algorithm}'; "
                f"choose from {list(self.SUPPORTED_ALGORITHMS)}"
            )
        return key

    @staticmethod
    def _normalize_size(size) -> Tuple[int, int]:
        if isinstance(size, bool):
            raise TypeError("size must be an integer or a pair [rows, cols]")
        if isinstance(size, (int, np.integer)):
            rows = cols = int(size)
        elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
            rows, cols = size
            if isinstance(rows, bool) or isinstance(cols, bool):
                raise TypeError("size values must be integers")
            if not isinstance(rows, (int, np.integer)) or not isinstance(cols, (int, np.integer)):
                raise TypeError("size values must be integers")
            rows, cols = int(rows), int(cols)
        else:
            raise TypeError("size must be an integer or a pair [rows, cols]")
        if rows <= 0 or cols <= 0:
            raise ValueError(f"maze size must be positive, got {[rows, cols]}")
        if rows < 3 or cols < 3:
            raise ValueError(f"maze size must be at least 3x3, got {[rows, cols]}")
        return rows, cols
