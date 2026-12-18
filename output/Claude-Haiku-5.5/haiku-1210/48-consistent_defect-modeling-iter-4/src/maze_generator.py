"""Maze generation facade supporting DFS and Prim algorithms plus wall removal."""

import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import (DEFAULT_DFS_START_POINT, DEFAULT_PRIM_START_POINT,
                    SUPPORTED_GENERATORS, PATH_VALUE, normalize_algorithm_name)
from maze_validator import (to_maze_array, parse_coordinate, is_in_bounds,
                            invalid_values, count_components)


def _as_int(value, label):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{label} must be an integer, got {type(value).__name__}")
    return int(value)


def validate_size(size):
    """Normalize a maze size into a (rows, columns) tuple of positive ints.

    Raises:
        TypeError: if size is not an int or a pair of ints.
        ValueError: if a dimension is not positive or the pair has the wrong length.
    """
    if isinstance(size, (int, np.integer)) and not isinstance(size, bool):
        dims = (_as_int(size, "size"), _as_int(size, "size"))
    else:
        if size is None or isinstance(size, (str, bytes)):
            raise TypeError("size must be an int or a (rows, columns) pair")
        try:
            seq = list(size)
        except TypeError as exc:
            raise TypeError("size must be an int or a (rows, columns) pair") from exc
        if len(seq) != 2:
            raise ValueError(f"size must contain exactly two dimensions, got {len(seq)}")
        dims = (_as_int(seq[0], "rows"), _as_int(seq[1], "columns"))
    if dims[0] <= 0 or dims[1] <= 0:
        raise ValueError(f"maze dimensions must be positive integers, got {dims}")
    return dims


class MazeGenerator:
    """Generates mazes and performs post-processing wall removal."""

    def __init__(self):
        self.size = None
        self.start_point = None

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze with the given algorithm ("dfs" or "prim").

        Args:
            algorithm: generation algorithm name.
            size: int or (rows, columns) of the maze matrix.
            start_point: [row, column]; defaults to [0, 0] for DFS and [1, 1] for PRIM.
            seed: optional random seed for reproducible mazes.

        Returns:
            dict with success, algorithm, maze_matrix, start_point, end_point,
            generation_time (seconds) and error (None or message).
        """
        algo = normalize_algorithm_name(algorithm, SUPPORTED_GENERATORS)
        if algo is None:
            return self._failure(
                algorithm,
                f"unsupported generation algorithm: {algorithm!r}; choose 'dfs' or 'prim'")
        try:
            dims = validate_size(size)
            if start_point is None:
                default = DEFAULT_DFS_START_POINT if algo == "dfs" else DEFAULT_PRIM_START_POINT
                start = parse_coordinate(default, "start point")
            else:
                start = parse_coordinate(start_point, "start point")
            if not is_in_bounds(start, dims):
                raise ValueError(
                    f"start point {list(start)} is out of bounds for maze size {dims}")

            rng = random.Random(seed)
            generator = DFSGenerator() if algo == "dfs" else PrimGenerator()
            began = time.perf_counter()
            maze, start_out, end_out = generator.generate(dims, start, rng)
            elapsed = time.perf_counter() - began
        except (TypeError, ValueError, RuntimeError) as exc:
            return self._failure(algorithm, str(exc))

        self.size = dims
        self.start_point = list(start_out)
        return {
            "success": True,
            "algorithm": algo,
            "maze_matrix": maze,
            "start_point": list(start_out),
            "end_point": list(end_out),
            "generation_time": float(elapsed),
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove walls that separate two adjacent path cells.

        Randomly removes up to ``wall_count`` such walls (1 becomes 0). Removing
        these walls never disconnects the maze, and connectivity is verified.

        Returns:
            numpy.ndarray with the same dtype and shape as the input.

        Raises:
            TypeError / ValueError for invalid inputs.
        """
        arr = to_maze_array(maze_matrix)
        bad = invalid_values(arr)
        if bad:
            raise ValueError(f"maze matrix contains values other than 0 and 1: {bad}")
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        rows, cols = arr.shape
        result = arr.copy()
        open_before = count_components((arr == PATH_VALUE).tolist())

        candidates = []
        for r in range(rows):
            for c in range(cols):
                if arr[r, c] == PATH_VALUE:
                    continue
                horizontal = 0 < c < cols - 1 and arr[r, c - 1] == PATH_VALUE \
                    and arr[r, c + 1] == PATH_VALUE
                vertical = 0 < r < rows - 1 and arr[r - 1, c] == PATH_VALUE \
                    and arr[r + 1, c] == PATH_VALUE
                if horizontal or vertical:
                    candidates.append((r, c))

        rng = random.Random(seed)
        rng.shuffle(candidates)
        removal_count = min(int(wall_count), len(candidates))
        for r, c in candidates[:removal_count]:
            result[r, c] = PATH_VALUE

        open_after = count_components((result == PATH_VALUE).tolist())
        if open_after > open_before:
            raise RuntimeError("connectivity check failed after wall removal")
        return result

    @staticmethod
    def _failure(algorithm, message):
        return {
            "success": False,
            "algorithm": str(algorithm),
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": message,
        }
