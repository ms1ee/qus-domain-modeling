"""Maze generation facade and wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms._common import (
    bfs_distances,
    ensure_matrix,
    normalize_algorithm,
    parse_point,
    check_bounds,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import (
    DFS_DEFAULT_START,
    GENERATION_ALGORITHMS,
    MIN_MAZE_SIZE,
    MIN_PRIM_MAZE_SIZE,
    PATH_VALUE,
    PRIM_DEFAULT_START,
    WALL_VALUE,
)


class MazeGenerator:
    """Generate mazes with DFS or PRIM and post-process them."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or (rows, cols).
            start_point: [row, col]; defaults to [0, 0] for DFS and [1, 1] for PRIM.

        Returns:
            dict with maze_matrix, start_point, end_point, generation_time,
            statistics, algorithm and size.

        Raises:
            ValueError: for unsupported algorithms, invalid sizes or start points.
        """
        if not isinstance(algorithm, str):
            raise ValueError(f"algorithm must be a string, got {type(algorithm).__name__}")
        key = normalize_algorithm(algorithm, GENERATION_ALGORITHMS)
        if key is None:
            raise ValueError(
                f"unsupported generation algorithm {algorithm!r}; expected 'dfs' or 'prim'"
            )
        rows, cols = self._normalize_size(size)

        if key == "dfs":
            default = DFS_DEFAULT_START
            start = self._resolve_start(start_point, default, rows, cols, parity=0)
            began = time.perf_counter()
            matrix = generate_dfs_maze(rows, cols, tuple(start), self._rng)
            elapsed = time.perf_counter() - began
        else:
            if rows < MIN_PRIM_MAZE_SIZE or cols < MIN_PRIM_MAZE_SIZE:
                raise ValueError(
                    f"PRIM maze must be at least {MIN_PRIM_MAZE_SIZE}x{MIN_PRIM_MAZE_SIZE}, "
                    f"got {rows}x{cols}"
                )
            default = PRIM_DEFAULT_START
            start = self._resolve_start(start_point, default, rows, cols, parity=1)
            began = time.perf_counter()
            matrix = generate_prim_maze(rows, cols, tuple(start), self._rng)
            elapsed = time.perf_counter() - began

        end = self._farthest_point(matrix, start)
        open_cells = int(np.count_nonzero(matrix == PATH_VALUE))
        return {
            "maze_matrix": matrix,
            "start_point": start,
            "end_point": end,
            "generation_time": elapsed,
            "statistics": {
                "time_seconds": elapsed,
                "open_cells": open_cells,
                "wall_cells": int(matrix.size - open_cells),
                "total_cells": int(matrix.size),
            },
            "algorithm": key,
            "size": [rows, cols],
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Remove ``wall_count`` walls that lie between two adjacent path cells.

        A candidate wall is a wall cell with path cells on both sides along a
        row or a column. Exactly min(wall_count, candidates) walls are removed.
        Connectivity is verified: every cell reachable before removal remains
        reachable afterwards; otherwise the original matrix copy is returned.

        Returns:
            numpy.ndarray with the same dtype as the input.

        Raises:
            ValueError: for invalid matrices or negative/non-integer wall counts.
        """
        matrix = ensure_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = matrix.shape
        result = matrix.copy()
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] != WALL_VALUE:
                    continue
                horizontal = result[r, c - 1] == PATH_VALUE and result[r, c + 1] == PATH_VALUE
                vertical = result[r - 1, c] == PATH_VALUE and result[r + 1, c] == PATH_VALUE
                if horizontal or vertical:
                    candidates.append((r, c))

        open_positions = np.argwhere(matrix == PATH_VALUE)
        start = None
        before = set()
        if open_positions.size:
            start = (int(open_positions[0][0]), int(open_positions[0][1]))
            before = set(bfs_distances(matrix, start))

        count = min(int(wall_count), len(candidates))
        for r, c in self._rng.sample(candidates, count):
            result[r, c] = PATH_VALUE

        if start is not None:
            after = set(bfs_distances(result, start))
            if not before.issubset(after):
                return matrix.copy()
        return result

    # ----------------------------------------------------------------- helpers

    @staticmethod
    def _normalize_size(size):
        if isinstance(size, (list, tuple)):
            if len(size) != 2:
                raise ValueError(f"size must be an int or (rows, cols), got {size!r}")
            rows, cols = size
        else:
            rows = cols = size
        values = []
        for value in (rows, cols):
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise ValueError(f"maze size must be an integer, got {value!r}")
            if value < MIN_MAZE_SIZE:
                raise ValueError(f"maze size must be a positive integer, got {value}")
            values.append(int(value))
        return values[0], values[1]

    @staticmethod
    def _resolve_start(start_point, default, rows, cols, parity):
        point = list(default) if start_point is None else parse_point(start_point, "start_point")
        check_bounds(point, (rows, cols), "start_point")
        if point[0] % 2 != parity or point[1] % 2 != parity:
            raise ValueError(
                f"start_point {point} is not a cell position; cell coordinates must both be "
                f"{'even' if parity == 0 else 'odd'} for this algorithm"
            )
        return point

    @staticmethod
    def _farthest_point(matrix, start):
        distances = bfs_distances(matrix, (start[0], start[1]))
        far = max(distances.items(), key=lambda item: (item[1], item[0]))[0]
        return [far[0], far[1]]
