"""Maze generation facade: DFS and Prim generators, plus wall removal."""

import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from common import bfs_distances, check_maze_format, normalize_point
from config import DEFAULT_START_POINT, MAX_MAZE_DIMENSION


def _parse_size(size):
    """Parse an int or (height, width) pair into a validated tuple."""
    if isinstance(size, bool):
        raise ValueError("size must be a positive integer or a (height, width) pair")
    if isinstance(size, (int, np.integer)):
        height = width = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        values = []
        for value in size:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise ValueError(f"size values must be integers, got {size!r}")
            values.append(int(value))
        height, width = values
    else:
        raise ValueError("size must be a positive integer or a (height, width) pair")
    if height <= 0 or width <= 0:
        raise ValueError(f"maze size must be positive, got {size!r}")
    if height > MAX_MAZE_DIMENSION or width > MAX_MAZE_DIMENSION:
        raise ValueError(f"maze dimensions must not exceed {MAX_MAZE_DIMENSION}, got {size!r}")
    return height, width


class MazeGenerator:
    """Generates mazes with DFS or Prim and removes walls from existing mazes."""

    SUPPORTED_ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)
        self._generators = {"dfs": DFSGenerator(), "prim": PrimGenerator()}

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (height, width) for the maze matrix shape.
            start_point: [row, col] starting coordinate (default [0, 0]).
            seed: optional random seed for reproducible output.

        Returns:
            dict with success, algorithm, size, maze_matrix (uint8 ndarray),
            start_point, end_point, generation_time, generation_stats, error.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self._generators:
            return self._error(
                f"unsupported algorithm {algorithm!r}; choose from {list(self.SUPPORTED_ALGORITHMS)}",
                key,
            )
        try:
            height, width = _parse_size(size)
            if start_point is None:
                start_point = list(DEFAULT_START_POINT)
            start = normalize_point(start_point, "start_point")
            if not (0 <= start[0] < height and 0 <= start[1] < width):
                raise ValueError(
                    f"start_point {list(start)} is out of bounds for maze size ({height}, {width})"
                )
        except ValueError as exc:
            return self._error(str(exc), key)

        rng = self._rng if seed is None else np.random.default_rng(seed)
        began = time.perf_counter()
        maze, start_list, end_list = self._generators[key].generate(height, width, start, rng)
        elapsed = time.perf_counter() - began

        open_cells = int(np.count_nonzero(maze == 0))
        return {
            "success": True,
            "algorithm": key,
            "size": [height, width],
            "maze_matrix": maze,
            "start_point": start_list,
            "end_point": end_list,
            "generation_time": float(elapsed),
            "generation_stats": {
                "open_cells": open_cells,
                "wall_cells": int(maze.size - open_cells),
            },
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove wall cells (1 -> 0) from a maze.

        The input matrix is not modified. Removing walls never disconnects open
        cells, and connectivity is verified after removal.

        Raises:
            ValueError: for invalid matrices or wall_count values.
        Returns:
            numpy.ndarray (uint8) with the walls removed.
        """
        errors = check_maze_format(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        result = np.array(maze_matrix, dtype=np.uint8, copy=True)
        open_positions = np.argwhere(result == 0)
        if open_positions.size == 0:
            raise ValueError("maze has no open cells to verify connectivity")
        anchor = (int(open_positions[0][0]), int(open_positions[0][1]))
        before = bfs_distances(result, anchor)

        walls = np.argwhere(result == 1)
        order = self._rng.permutation(len(walls))
        for index in order[: int(wall_count)]:
            row, col = walls[index]
            result[row, col] = 0

        after = bfs_distances(result, anchor)
        if not set(before).issubset(after):
            raise RuntimeError("connectivity verification failed after wall removal")
        return result

    @staticmethod
    def _error(message, key):
        return {
            "success": False,
            "algorithm": key,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "generation_stats": None,
            "error": message,
        }
