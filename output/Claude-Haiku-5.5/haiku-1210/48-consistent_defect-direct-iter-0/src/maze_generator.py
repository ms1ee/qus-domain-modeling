"""Maze generation facade and wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms import dfs_generator, prim_generator
from algorithms.common import is_inside, normalize_name, parse_point, parse_size
from config import (DFS_DEFAULT_START, GENERATION_ALGORITHMS, PATH_VALUE,
                    PRIM_DEFAULT_START, PRIM_MIN_SIZE, WALL_VALUE)
from maze_validator import MazeValidator


class MazeGenerator:
    """Generates mazes with DFS or PRIM and removes walls for variety."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: optional [row, col]; defaults to [0,0] for DFS and
                [1,1] for PRIM. The start is snapped to the maze cell grid.

        Returns:
            dict with success, error, algorithm, maze_matrix (numpy array),
            start_point ([row, col]), end_point ([row, col]), generation_time
            (seconds), size.
        """
        began = time.perf_counter()
        name = normalize_name(algorithm, GENERATION_ALGORITHMS)
        if name is None:
            return self._error(f"Unsupported generation algorithm {algorithm!r}; choose from "
                               f"{GENERATION_ALGORITHMS}", algorithm, began)
        try:
            rows, cols = parse_size(size)
            if name == "prim" and (rows < PRIM_MIN_SIZE or cols < PRIM_MIN_SIZE):
                raise ValueError(f"PRIM generation requires dimensions of at least "
                                 f"{PRIM_MIN_SIZE}, got {(rows, cols)}")
            if start_point is None:
                start = DFS_DEFAULT_START if name == "dfs" else PRIM_DEFAULT_START
            else:
                start = parse_point(start_point, "start_point")
            if not is_inside((rows, cols), start):
                raise ValueError(f"start_point {list(start)} is out of bounds for maze of "
                                 f"size {(rows, cols)}")
            if name == "dfs":
                matrix, real_start, real_end = dfs_generator.generate(rows, cols, start,
                                                                      self._rng)
            else:
                matrix, real_start, real_end = prim_generator.generate(rows, cols, start,
                                                                       self._rng)
        except ValueError as exc:
            return self._error(str(exc), name, began)

        elapsed = time.perf_counter() - began
        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "maze_matrix": matrix,
            "start_point": [int(real_start[0]), int(real_start[1])],
            "end_point": [int(real_end[0]), int(real_end[1])],
            "generation_time": elapsed,
            "size": [rows, cols],
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Remove interior walls that separate two path cells.

        A wall (1) is removed when the cells on both sides along a row or
        a column are paths (0). Removing such walls only adds connections,
        so existing connectivity is preserved. About `wall_count` walls are
        removed (fewer if not enough candidates exist).

        Returns:
            New numpy.ndarray with the selected walls turned into paths.

        Raises:
            ValueError: if the matrix or wall_count is invalid.
        """
        report = MazeValidator().validate(maze_matrix)
        if not report["valid"]:
            raise ValueError("Cannot remove walls from invalid maze: " + report["error_message"])
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must not be negative, got {wall_count}")

        result = np.array(maze_matrix, copy=True)
        rows, cols = result.shape
        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if result[row, col] != WALL_VALUE:
                    continue
                vertical_pair = (result[row - 1, col] == PATH_VALUE
                                 and result[row + 1, col] == PATH_VALUE)
                horizontal_pair = (result[row, col - 1] == PATH_VALUE
                                   and result[row, col + 1] == PATH_VALUE)
                if vertical_pair or horizontal_pair:
                    candidates.append((row, col))

        count = min(int(wall_count), len(candidates))
        for row, col in self._rng.sample(candidates, count):
            result[row, col] = PATH_VALUE
        return result

    @staticmethod
    def _error(message, algorithm, began):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": time.perf_counter() - began,
            "size": None,
        }
