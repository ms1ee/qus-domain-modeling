"""Maze generation facade supporting DFS and Prim algorithms.

Size convention: ``size`` is the number of cells per dimension (an int for a
square maze or a (rows, cols) pair). The returned matrix has shape
(2*rows+1, 2*cols+1), so walls surround every cell.

Start point convention: ``start_point`` is a cell index [row, col] with
0 <= row < rows and 0 <= col < cols (default [0, 0]). The returned
``start_point`` and ``end_point`` are matrix coordinates [row, col] of open cells.
"""

import random
import time

import numpy as np

from algorithms.common import (
    count_components,
    farthest_open_cell,
    inspect_maze,
    to_point,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import PATH, WALL

GENERATORS = {"dfs": generate_dfs_maze, "prim": generate_prim_maze}


def parse_size(size):
    """Parse ``size`` into (rows, cols) cell counts.

    Raises:
        TypeError: if size is not an int or a pair of ints.
        ValueError: if a dimension is not positive.
    """
    if isinstance(size, (bool, np.bool_)):
        raise TypeError("size must be an int or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (tuple, list, np.ndarray)) and len(size) == 2:
        values = list(size)
        for value in values:
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
                raise TypeError(f"size entries must be integers, got {value!r}")
        rows, cols = int(values[0]), int(values[1])
    else:
        raise TypeError("size must be an int or a (rows, cols) pair")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got rows={rows}, cols={cols}")
    return rows, cols


class MazeGenerator:
    """Generate mazes and remove walls from existing mazes."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) number of cells.
            start_point: [row, col] starting cell (default [0, 0]).
            seed: optional integer for reproducible output.

        Returns:
            dict with keys success, error, algorithm, maze_matrix (uint8 ndarray),
            start_point, end_point (matrix coordinates), generation_time
            (seconds), maze_shape.
        """
        try:
            algo = self._normalize_algorithm(algorithm)
            rows, cols = parse_size(size)
            start_cell = self._parse_start(start_point, rows, cols)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        rng = random.Random(seed) if seed is not None else self._rng
        t0 = time.perf_counter()
        maze = GENERATORS[algo](rows, cols, start_cell, rng)
        elapsed = time.perf_counter() - t0

        sr, sc = start_cell
        start_matrix = (2 * sr + 1, 2 * sc + 1)
        end_matrix = farthest_open_cell(maze, start_matrix)
        return {
            "success": True,
            "error": None,
            "algorithm": algo,
            "maze_matrix": maze,
            "start_point": [start_matrix[0], start_matrix[1]],
            "end_point": [end_matrix[0], end_matrix[1]],
            "generation_time": float(elapsed),
            "maze_shape": [int(maze.shape[0]), int(maze.shape[1])],
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls while preserving connectivity.

        A wall is removed only if it touches an open cell, so the number of
        connected components never increases. The outer boundary is kept.
        The number of walls actually removed is stored in
        ``self.last_removed_count`` (it may be smaller than requested when not
        enough eligible walls exist).

        Args:
            maze_matrix: 2-D 0/1 array (not modified).
            wall_count: number of walls to remove (>= 0).
            seed: optional integer for reproducible output.

        Returns:
            New uint8 numpy array with walls removed.

        Raises:
            TypeError / ValueError with a descriptive message on invalid input.
        """
        maze, errors = inspect_maze(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        result = maze.copy()
        h, w = result.shape
        walls_before = int(np.count_nonzero(result == WALL))
        components_before = count_components(result)

        candidates = [
            (r, c)
            for r in range(1, h - 1)
            for c in range(1, w - 1)
            if result[r, c] == WALL
        ]
        rng = random.Random(seed) if seed is not None else self._rng
        rng.shuffle(candidates)

        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            if not self._touches_open(result, r, c):
                continue  # would create an isolated open cell
            result[r, c] = PATH
            removed += 1

        walls_after = int(np.count_nonzero(result == WALL))
        if walls_after != walls_before - removed:
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if count_components(result) > components_before:
            raise RuntimeError("wall removal verification failed: connectivity broken")

        self.last_removed_count = removed
        return result

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _normalize_algorithm(algorithm):
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string")
        key = algorithm.strip().lower()
        if key not in GENERATORS:
            raise ValueError(f"unsupported algorithm '{algorithm}'; choose from {list(GENERATORS)}")
        return key

    @staticmethod
    def _parse_start(start_point, rows, cols):
        if start_point is None:
            return (0, 0)
        r, c = to_point(start_point, "start_point")
        if not (0 <= r < rows and 0 <= c < cols):
            raise ValueError(
                f"start_point [{r}, {c}] is out of bounds for {rows}x{cols} cells"
            )
        return (r, c)

    @staticmethod
    def _touches_open(maze, r, c):
        h, w = maze.shape
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < h and 0 <= nc < w and maze[nr, nc] == PATH:
                return True
        return False

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "maze_shape": None,
        }
