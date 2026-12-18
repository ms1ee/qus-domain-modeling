"""Maze generation facade with post-processing (wall removal)."""

import time
from typing import Optional

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import DEFAULT_START_POINT, MIN_MAZE_SIZE
from maze_validator import MazeValidator
from utils.grid import farthest_open_cell, is_connected, open_neighbors, parse_point

GENERATORS = {
    "dfs": generate_dfs_maze,
    "prim": generate_prim_maze,
}


class MazeGenerator:
    """Generate, post-process and inspect mazes.

    Conventions:
        * ``size`` is an int (square) or a (rows, cols) pair. Even dimensions
          are reduced by one so that the maze grid has walls on both sides of
          every cell; the actual shape is returned in the result.
        * ``start_point`` is a [row, column] coordinate in the maze matrix.
          It is snapped to the nearest cell (odd-odd position) if necessary.
        * ``end_point`` is the open cell farthest from the start point.
    """

    def __init__(self, seed: Optional[int] = None):
        self.rng = np.random.default_rng(seed)
        self.validator = MazeValidator()
        self.last_removed_count = 0

    @staticmethod
    def _normalize_size(size):
        """Return (rows, cols) as odd integers; raise ValueError on bad input."""
        if isinstance(size, (bool, np.bool_)):
            raise ValueError("maze size must be an integer or a (rows, cols) pair, not a boolean")
        if isinstance(size, (int, np.integer)):
            rows = cols = int(size)
        elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
            values = []
            for v in size:
                if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)):
                    raise ValueError(f"maze size components must be integers, got {v!r}")
                values.append(int(v))
            rows, cols = values
        else:
            raise ValueError("maze size must be an integer or a (rows, cols) pair")

        if rows < 0 or cols < 0:
            raise ValueError(f"maze size must be positive, got {rows}x{cols}")
        if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
            raise ValueError(f"maze size must be at least {MIN_MAZE_SIZE} in each dimension, got {rows}x{cols}")
        if rows % 2 == 0:
            rows -= 1
        if cols % 2 == 0:
            cols -= 1
        return rows, cols

    @staticmethod
    def _failure(message: str) -> dict:
        return {
            "success": False,
            "error": message,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "shape": None,
            "statistics": {},
        }

    def generate(self, algorithm: str, size, start_point=None) -> dict:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: Maze dimension(s).
            start_point: [row, col] starting point, default [0, 0].

        Returns:
            dict with success, error, maze_matrix (uint8 ndarray), start_point,
            end_point, generation_time, shape and statistics. On failure
            success is False and error describes the problem.
        """
        if not isinstance(algorithm, str):
            return self._failure("algorithm must be a string: 'dfs' or 'prim'")
        name = algorithm.strip().lower()
        if name not in GENERATORS:
            return self._failure(f"unsupported generation algorithm {algorithm!r}; choose 'dfs' or 'prim'")

        try:
            rows, cols = self._normalize_size(size)
        except ValueError as exc:
            return self._failure(str(exc))

        if start_point is None:
            start_point = DEFAULT_START_POINT
        try:
            sp = parse_point(start_point)
        except ValueError as exc:
            return self._failure(f"invalid start point: {exc}")
        if not (0 <= sp[0] < rows and 0 <= sp[1] < cols):
            return self._failure(
                f"start point {list(sp)} is out of bounds for maze shape {rows}x{cols}"
            )

        cell_rows = (rows - 1) // 2
        cell_cols = (cols - 1) // 2
        cr = min(sp[0] // 2, cell_rows - 1)
        cc = min(sp[1] // 2, cell_cols - 1)
        start_matrix = (2 * cr + 1, 2 * cc + 1)

        t0 = time.perf_counter()
        maze = GENERATORS[name](rows, cols, start_matrix, self.rng)
        elapsed = time.perf_counter() - t0
        maze = np.asarray(maze, dtype=np.uint8)

        end_point, _ = farthest_open_cell(maze, start_matrix)
        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": [int(start_matrix[0]), int(start_matrix[1])],
            "end_point": [int(end_point[0]), int(end_point[1])],
            "generation_time": float(elapsed),
            "shape": [rows, cols],
            "statistics": {
                "open_cells": int(np.count_nonzero(maze == 0)),
                "wall_cells": int(np.count_nonzero(maze == 1)),
            },
        }

    def remove_walls(self, maze_matrix, wall_count: int) -> np.ndarray:
        """Randomly remove up to ``wall_count`` interior walls.

        Only walls adjacent to at least two open cells are candidates, so each
        removal creates an alternative route. Connectivity of the open cells is
        verified after removal; if verification fails the original maze is
        returned unchanged.

        Raises:
            ValueError: If the maze is invalid or wall_count is not a
                non-negative integer.

        Returns:
            Optimized uint8 maze matrix. ``self.last_removed_count`` holds the
            number of walls actually removed.
        """
        arr, errors = self.validator.inspect_matrix(maze_matrix)
        if arr is None:
            raise ValueError("invalid maze matrix: " + "; ".join(errors))
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be a non-negative integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        base_check = self.validator.validate(arr)
        if not base_check["valid"]:
            raise ValueError("maze must be valid and connected before removing walls: " + base_check["message"])

        maze = arr.copy()
        rows, cols = maze.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] == 1 and len(open_neighbors(maze, (r, c))) >= 2:
                    candidates.append((r, c))

        self.last_removed_count = 0
        if not candidates or wall_count == 0:
            return maze

        order = self.rng.permutation(len(candidates))
        removed = 0
        for idx in order:
            if removed >= wall_count:
                break
            r, c = candidates[int(idx)]
            if maze[r, c] == 0:
                continue
            if len(open_neighbors(maze, (r, c))) < 2:
                continue
            maze[r, c] = 0
            removed += 1

        if not is_connected(maze):
            # Should not happen (removing walls cannot disconnect open cells),
            # but keep the original maze if verification fails.
            return arr.copy()

        self.last_removed_count = removed
        return maze
