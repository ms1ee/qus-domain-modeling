"""Maze generation facade.

Generates perfect mazes with DFS or Prim, supports custom start points and
removal of walls after generation while keeping connectivity.

Maze convention: 0 = open cell, 1 = wall. Cells live on even coordinates
(row and column both even); odd coordinates hold passages or walls. Because
of this the maze always has an odd shape: an even requested size is increased
by one so that the bottom-right corner is a cell.
"""

import random
import time

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import PATH, WALL
from maze_validator import coerce_maze_matrix, count_connected_components, normalize_point

GENERATORS = {
    "dfs": generate_dfs_maze,
    "prim": generate_prim_maze,
}


def _resolve_shape(size):
    """Return the (rows, cols) shape, both odd and positive."""
    if isinstance(size, (tuple, list)):
        if len(size) != 2:
            raise ValueError("size pair must contain exactly 2 values (rows, cols)")
        rows, cols = size
    else:
        rows = cols = size
    for value in (rows, cols):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError("size must be an integer or a (rows, cols) pair of integers")
        if value <= 0:
            raise ValueError(f"maze size must be positive, got {value}")
    rows = int(rows)
    cols = int(cols)
    if rows % 2 == 0:
        rows += 1
    if cols % 2 == 0:
        cols += 1
    return rows, cols


class MazeGenerator:
    """Generates and post-processes mazes."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols). Even sizes are increased by one.
            start_point: [row, col] start; default [0, 0]. Odd coordinates are
                snapped down to the nearest cell position.

        Returns a dict with keys: success, error, algorithm, maze_matrix,
        start_point, end_point, generation_time, shape, start_point_adjusted.
        Errors are reported through ``success`` / ``error`` instead of raising.
        """
        name = algorithm.lower().strip() if isinstance(algorithm, str) else None
        if name not in GENERATORS:
            return self._failure(
                algorithm, f"unsupported generation algorithm {algorithm!r}; "
                           "choose from dfs, prim")
        try:
            rows, cols = _resolve_shape(size)
            requested = (0, 0) if start_point is None else normalize_point(
                start_point, "start_point")
            if not (0 <= requested[0] < rows and 0 <= requested[1] < cols):
                raise ValueError(
                    f"start_point {list(requested)} is out of bounds for a "
                    f"maze of shape {rows}x{cols}")
            snapped = (requested[0] - requested[0] % 2,
                       requested[1] - requested[1] % 2)

            t0 = time.perf_counter()
            maze = GENERATORS[name](rows, cols, snapped, self._rng)
            elapsed = time.perf_counter() - t0
        except (TypeError, ValueError) as exc:
            return self._failure(algorithm, str(exc))

        end = (rows - 1, cols - 1)
        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": [snapped[0], snapped[1]],
            "end_point": [end[0], end[1]],
            "generation_time": float(elapsed),
            "shape": (rows, cols),
            "start_point_adjusted": snapped != requested,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls and return a new maze matrix.

        The input matrix is not modified. Border walls are preserved. After
        removal the function verifies that the number of walls dropped by
        exactly ``wall_count`` and that connectivity is preserved.

        Raises TypeError / ValueError with a descriptive message on invalid
        input (the returned type is always numpy.ndarray).
        """
        arr, errors = coerce_maze_matrix(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(
                wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        wall_count = int(wall_count)
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = arr.shape
        interior = np.zeros((rows, cols), dtype=bool)
        interior[1:-1, 1:-1] = True
        candidates = [(int(r), int(c)) for r, c in np.argwhere((arr == WALL) & interior)]
        if wall_count > len(candidates):
            raise ValueError(
                f"wall_count {wall_count} exceeds the number of removable interior "
                f"walls ({len(candidates)})")

        walls_before = int(np.count_nonzero(arr == WALL))
        components_before = count_connected_components(arr)

        result = arr.copy()
        chosen = self._rng.sample(candidates, wall_count) if wall_count else []
        for r, c in chosen:
            result[r, c] = PATH

        walls_after = int(np.count_nonzero(result == WALL))
        if walls_before - walls_after != wall_count:
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if count_connected_components(result) > components_before:
            raise RuntimeError("wall removal verification failed: connectivity broken")
        return result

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
            "shape": None,
            "start_point_adjusted": False,
        }
