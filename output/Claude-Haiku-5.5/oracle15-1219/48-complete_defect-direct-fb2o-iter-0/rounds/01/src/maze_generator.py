"""Maze generation (DFS and Prim) and wall removal post-processing."""

import random
import time

import numpy as np

from algorithms.common import (
    count_regions,
    check_binary_grid,
    in_bounds,
    iter_neighbors,
    last_cell_index,
    snap_to_cell,
    to_coordinate,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import MAX_MAZE_DIMENSION, MIN_MAZE_DIMENSION, PASSABLE, WALL

GENERATORS = {
    "dfs": generate_dfs_maze,
    "prim": generate_prim_maze,
}


class MazeGenerator:
    """Generates mazes and optionally removes walls from them.

    Args:
        seed: Optional integer seed for reproducible mazes.
    """

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: ``"dfs"`` or ``"prim"``.
            size: Positive int (square) or ``(rows, cols)`` pair, each at least 3.
            start_point: Optional ``[row, column]`` starting point. Defaults to
                ``[0, 0]``. Points on odd indices are snapped to the cell at or
                above-left of them.

        Returns:
            dict: success (bool), error (str or None), algorithm, maze_matrix
            (numpy.ndarray uint8 of 0/1), start_point, end_point (both
            ``[row, column]``), generation_time (float seconds), statistics (dict).
            On failure maze_matrix and points are None.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else algorithm
        try:
            if name not in GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm {algorithm!r}; choose from dfs, prim"
                )
            rows, cols = self._parse_size(size)
            requested = [0, 0] if start_point is None else to_coordinate(start_point)
            if not in_bounds((rows, cols), requested):
                raise ValueError(
                    f"start point {list(requested)} is out of bounds for maze of size {rows}x{cols}"
                )
        except (TypeError, ValueError) as exc:
            return self._failure(algorithm, str(exc))

        start = snap_to_cell(requested, rows, cols)
        end = (last_cell_index(rows), last_cell_index(cols))
        if end == start:
            end = (0, 0)

        began = time.perf_counter()
        try:
            maze = GENERATORS[name](rows, cols, start, self._rng)
        except Exception as exc:  # noqa: BLE001 - report rather than crash
            return self._failure(algorithm, f"maze generation failed: {exc}")
        elapsed = time.perf_counter() - began

        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "generation_time": elapsed,
            "statistics": self._statistics(maze, elapsed),
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove walls while keeping the maze connected.

        Only walls touching at least one passable cell are candidates. Opening
        such a wall joins it to an already-connected region, so connectivity is
        preserved; the result is verified before being returned.

        Args:
            maze_matrix: Original 2D maze matrix (0/1).
            wall_count: Number of walls to attempt to remove (non-negative int).

        Returns:
            numpy.ndarray: Optimised uint8 maze with up to ``wall_count`` walls removed.
            The number actually removed is stored in ``last_removed_count``.

        Raises:
            TypeError: If ``wall_count`` is not an integer or the matrix is invalid type.
            ValueError: If ``wall_count`` is negative, the matrix is invalid,
                empty or disconnected.
        """
        grid = check_binary_grid(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        wall_count = int(wall_count)
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        passable = grid == PASSABLE
        regions = count_regions(passable)
        if regions == 0:
            raise ValueError("maze has no passable cells")
        if regions > 1:
            raise ValueError(
                f"maze is disconnected ({regions} regions); wall removal cannot keep it connected"
            )

        shape = grid.shape
        candidates = []
        for row, col in np.argwhere(grid == WALL):
            pos = (int(row), int(col))
            if any(passable[nb] for nb in iter_neighbors(pos, shape)):
                candidates.append(pos)
        self._rng.shuffle(candidates)

        result = grid.copy()
        removed = 0
        for pos in candidates:
            if removed >= wall_count:
                break
            if any(result[nb] == PASSABLE for nb in iter_neighbors(pos, shape)):
                result[pos] = PASSABLE
                removed += 1

        if count_regions(result == PASSABLE) != 1:
            # Verification failed; keep the original maze untouched.
            result = grid.copy()
            removed = 0

        self.last_removed_count = removed
        return result

    @staticmethod
    def _parse_size(size):
        if isinstance(size, np.ndarray):
            size = size.tolist()
        if isinstance(size, bool):
            raise TypeError("maze size must be an integer or a (rows, cols) pair")
        if isinstance(size, (int, np.integer)):
            rows = cols = int(size)
        elif isinstance(size, (list, tuple)) and len(size) == 2:
            rows, cols = size
            for value in (rows, cols):
                if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                    raise TypeError("maze size values must be integers")
            rows, cols = int(rows), int(cols)
        else:
            raise TypeError("maze size must be an integer or a (rows, cols) pair")
        for label, value in (("rows", rows), ("columns", cols)):
            if value < 0:
                raise ValueError(f"maze size must be positive, got negative {label} {value}")
            if value < MIN_MAZE_DIMENSION:
                raise ValueError(
                    f"maze {label} must be at least {MIN_MAZE_DIMENSION}, got {value}"
                )
            if value > MAX_MAZE_DIMENSION:
                raise ValueError(
                    f"maze {label} must be at most {MAX_MAZE_DIMENSION}, got {value}"
                )
        return rows, cols

    @staticmethod
    def _statistics(maze, elapsed):
        total = int(maze.size)
        walls = int(np.count_nonzero(maze == WALL))
        return {
            "generation_time": elapsed,
            "rows": int(maze.shape[0]),
            "columns": int(maze.shape[1]),
            "total_cells": total,
            "wall_count": walls,
            "open_count": total - walls,
            "wall_ratio": round(walls / total, 4),
        }

    @staticmethod
    def _failure(algorithm, message):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "statistics": {},
        }
