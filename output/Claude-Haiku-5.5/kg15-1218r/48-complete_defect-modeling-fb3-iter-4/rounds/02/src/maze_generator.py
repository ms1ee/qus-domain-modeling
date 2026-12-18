"""Maze generation facade and wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from grid_utils import (
    coerce_matrix,
    count_components,
    normalize_coordinate,
    normalize_size,
)

SUPPORTED_ALGORITHMS = ("dfs", "prim")


def _normalize_algorithm(algorithm):
    if not isinstance(algorithm, str):
        raise ValueError(f"algorithm must be a string, got {type(algorithm).__name__}")
    name = algorithm.strip().lower()
    if name not in SUPPORTED_ALGORITHMS:
        raise ValueError(
            f"unsupported generation algorithm {algorithm!r}; "
            f"choose from {', '.join(SUPPORTED_ALGORITHMS)}"
        )
    return name


def _normalize_start(start_point, shape):
    """Return the cell-aligned start point (defaults to [0, 0])."""
    if start_point is None:
        row, col = 0, 0
    else:
        row, col = normalize_coordinate(start_point, shape, "start point")
    return row - row % 2, col - col % 2


class MazeGenerator:
    """Generates mazes with DFS or PRIM and removes walls from existing mazes."""

    def __init__(self):
        self.size = None
        self.algorithm_name = None

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        algorithm:   "dfs" or "prim"
        size:        int or (rows, columns)
        start_point: [row, column] (default [0, 0])
        seed:        optional random seed for reproducible mazes

        Returns a dict with:
          success (bool), error (str), algorithm (str),
          maze_matrix (numpy.ndarray uint8 of 0/1 or None),
          start_point ([row, col]), end_point ([row, col]),
          generation_time (float seconds)
        """
        result = {
            "success": False,
            "error": "",
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
        try:
            name = _normalize_algorithm(algorithm)
            rows, cols = normalize_size(size)
            start = _normalize_start(start_point, (rows, cols))
        except ValueError as exc:
            result["error"] = str(exc)
            return result

        rng = random.Random(seed)
        generator = DFSGenerator() if name == "dfs" else PrimGenerator()
        t0 = time.perf_counter()
        matrix = generator.generate(rows, cols, start, rng)
        elapsed = time.perf_counter() - t0

        end = ((rows - 1) // 2 * 2, (cols - 1) // 2 * 2)
        self.size = (rows, cols)
        self.algorithm_name = name
        result.update(
            success=True,
            algorithm=name,
            maze_matrix=matrix.astype(np.uint8),
            start_point=[start[0], start[1]],
            end_point=[end[0], end[1]],
            generation_time=float(elapsed),
        )
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove wall_count random interior walls. See module-level remove_walls."""
        return remove_walls(maze_matrix, wall_count, seed)


def remove_walls(maze_matrix, wall_count, seed=None):
    """Randomly open wall_count walls and verify the maze stays connected.

    Only interior walls lying between two open cells are candidates, so the
    result keeps all open cells connected and creates extra loops.

    Returns a new numpy.ndarray (uint8) with the walls removed.
    Raises ValueError for invalid input and RuntimeError if verification fails.
    """
    arr = coerce_matrix(maze_matrix)
    if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
        raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
    wall_count = int(wall_count)
    if wall_count < 0:
        raise ValueError(f"wall_count must be non-negative, got {wall_count}")

    open_mask = arr == 0
    if count_components(open_mask) != 1:
        raise ValueError("maze must be fully connected before walls can be removed")

    rows, cols = arr.shape
    candidates = []
    for r in range(1, rows - 1):
        for c in range(1, cols - 1):
            if arr[r, c] == 1 and (
                (open_mask[r - 1, c] and open_mask[r + 1, c])
                or (open_mask[r, c - 1] and open_mask[r, c + 1])
            ):
                candidates.append((r, c))

    if wall_count > len(candidates):
        raise ValueError(
            f"requested {wall_count} wall removals but only {len(candidates)} "
            "removable walls exist"
        )

    rng = random.Random(seed)
    chosen = rng.sample(candidates, wall_count)
    result = arr.astype(np.uint8, copy=True)
    for r, c in chosen:
        result[r, c] = 0

    removed = int(np.count_nonzero(arr == 1)) - int(np.count_nonzero(result == 1))
    if removed != wall_count:
        raise RuntimeError(
            f"wall removal verification failed: expected {wall_count} removed, got {removed}"
        )
    if count_components(result == 0) != 1:
        raise RuntimeError("wall removal verification failed: maze connectivity was broken")
    return result
