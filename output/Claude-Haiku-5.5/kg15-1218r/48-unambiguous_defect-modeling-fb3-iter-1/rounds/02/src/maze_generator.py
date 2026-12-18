"""Maze generation facade with wall-removal post-processing."""

from __future__ import annotations

import numbers
import random

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.grid_utils import (
    check_matrix,
    count_open_regions,
    normalize_size as _unused_normalize_size,  # noqa: F401
    open_neighbors,
)
from algorithms.prim_generator import PrimGenerator

GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}


def _parse_size(size):
    """Parse an integer or (rows, cols) size into the requested matrix shape.

    Dimensions below 3 are raised to 3 so that a bordered maze exists.

    Raises:
        TypeError: when size values are not integers.
        ValueError: when size is malformed or non-positive.
    """
    if isinstance(size, (bool, np.bool_)):
        raise TypeError("size must be an integer or a (rows, cols) pair")
    if isinstance(size, numbers.Integral):
        dims = [int(size), int(size)]
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        dims = []
        for value in size:
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Integral):
                raise TypeError("size values must be integers")
            dims.append(int(value))
    else:
        raise ValueError("size must be an integer or a (rows, cols) pair")
    for value in dims:
        if value <= 0:
            raise ValueError(f"maze size must be positive, got {value}")
    return tuple(max(3, value) for value in dims)


def _odd_size(target):
    """Return the largest odd dimensions not exceeding the target dimensions."""
    return tuple(value if value % 2 == 1 else value - 1 for value in target)


class MazeGenerator:
    """Generate mazes with DFS or Prim and post-process them.

    Maze matrices use 1 for walls and 0 for paths. ``size`` is either an
    integer (square maze) or the matrix shape (rows, cols). The returned
    maze always has exactly the requested shape; even dimensions are padded
    with one extra wall row or column. ``start_point`` is a logical cell
    coordinate [row, col] (default [0, 0]); the returned start and end points
    are matrix coordinates.
    """

    def __init__(self):
        self.last_result = None

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: integer or (rows, cols) matrix dimensions.
            start_point: logical starting cell [row, col], default [0, 0].
            seed: optional integer seed for reproducible mazes.

        Returns:
            dict with success, algorithm, maze_matrix, start_point, end_point,
            generation_time, size. On failure success is False and error is set.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else str(algorithm)
        if key not in GENERATORS:
            return self._error(f"unsupported algorithm '{algorithm}'; use 'dfs' or 'prim'")
        try:
            target = _parse_size(size)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, numbers.Integral)):
            return self._error("seed must be an integer or None")

        internal = _odd_size(target)
        start = [0, 0] if start_point is None else start_point
        rng = random.Random(seed)
        generator = GENERATORS[key](rng)
        try:
            result = generator.generate(internal, start)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))

        maze = result["maze_matrix"]
        pad_rows = target[0] - internal[0]
        pad_cols = target[1] - internal[1]
        if pad_rows or pad_cols:
            maze = np.pad(maze, ((0, pad_rows), (0, pad_cols)),
                          mode="constant", constant_values=1).astype(np.uint8)
        result["maze_matrix"] = maze
        result.update({
            "success": True,
            "algorithm": key,
            "size": tuple(int(v) for v in maze.shape),
            "error": None,
        })
        self.last_result = result
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove a number of interior walls while preserving connectivity.

        Only walls that touch at least one open cell are candidates, so no
        isolated region can be created. Border walls are never removed.

        Args:
            maze_matrix: original maze matrix.
            wall_count: number of walls to remove (capped by available candidates).
            seed: optional integer seed.

        Returns:
            numpy.ndarray (uint8) with the walls removed.

        Raises:
            TypeError: when wall_count is not an integer.
            ValueError: when wall_count is negative, the matrix is invalid, or
                the removal fails verification.
        """
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, numbers.Integral):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {int(wall_count)}")
        arr, errors = check_matrix(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))

        rows, cols = arr.shape
        regions_before = count_open_regions(arr)
        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if arr[row, col] == 1 and any(True for _ in open_neighbors(arr, row, col)):
                    candidates.append((row, col))

        count = min(int(wall_count), len(candidates))
        rng = random.Random(seed)
        chosen = rng.sample(candidates, count) if count > 0 else []

        result = arr.copy()
        for row, col in chosen:
            result[row, col] = 0

        removed = int(np.count_nonzero(arr != result))
        if removed != count:
            raise ValueError("wall removal verification failed: unexpected number of changes")
        if count_open_regions(result) > regions_before:
            raise ValueError("wall removal verification failed: maze connectivity was broken")
        return result

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
        }
