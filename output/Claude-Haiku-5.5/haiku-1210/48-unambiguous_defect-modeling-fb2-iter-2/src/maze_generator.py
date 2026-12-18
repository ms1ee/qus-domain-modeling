"""Maze generation facade: DFS/Prim generation, wall removal and timing."""

import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from algorithms._common import (
    DIRECTIONS,
    count_components,
    free_mask,
    normalize_point,
    validate_grid,
)

SUPPORTED_ALGORITHMS = ("dfs", "prim")
MIN_DIMENSION = 3


def _parse_size(size):
    """Return (rows, cols) from an int or (rows, cols) pair; raise ValueError if invalid."""
    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            raise ValueError("size must be an integer or a (rows, columns) pair")
        rows, cols = size
    else:
        rows = cols = size
    parsed = []
    for name, value in (("rows", rows), ("columns", cols)):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"maze {name} must be an integer, got {value!r}")
        if value < 0:
            raise ValueError(f"maze {name} must be positive, got {value}")
        if value < MIN_DIMENSION:
            raise ValueError(f"maze {name} must be at least {MIN_DIMENSION}, got {value}")
        parsed.append(int(value))
    return parsed[0], parsed[1]


def _failure(algorithm, message):
    return {
        "success": False,
        "algorithm": algorithm if isinstance(algorithm, str) else None,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
        "error": message,
    }


class MazeGenerator:
    """Generates and post-processes mazes.

    Mazes use 0 for path and 1 for wall. Cells are located at even coordinates,
    so the returned maze shape is (2*cells-1) per dimension; a requested size
    that is even is reduced by one row/column to keep the maze well-formed.
    """

    def __init__(self, seed=None):
        self.seed = seed
        self._rng = random.Random(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, columns); each dimension must be at least 3.
            start_point: [row, column] start; defaults to [0, 0]. It is snapped
                to the cell at or above-left of it, and that snapped cell is
                returned as start_point.

        Returns:
            dict with keys success, algorithm, maze_matrix (uint8 ndarray),
            start_point, end_point, generation_time, error.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in SUPPORTED_ALGORITHMS:
            return _failure(algorithm, f"unsupported algorithm {algorithm!r}; "
                                       f"choose one of 'dfs', 'prim'")
        try:
            rows, cols = _parse_size(size)
            start = [0, 0] if start_point is None else normalize_point(start_point, "start_point")
            cell_rows = (rows + 1) // 2
            cell_cols = (cols + 1) // 2
            full_rows = 2 * cell_rows - 1
            full_cols = 2 * cell_cols - 1
            sr, sc = start
            if not (0 <= sr < full_rows and 0 <= sc < full_cols):
                raise ValueError(
                    f"start_point {list(start)} is out of bounds for maze of shape "
                    f"{full_rows}x{full_cols}")
            snapped = (sr - sr % 2, sc - sc % 2)
            start_cell = (snapped[0] // 2, snapped[1] // 2)

            t0 = time.perf_counter()
            if name == "dfs":
                matrix = DFSGenerator(cell_rows, cell_cols, self._rng).generate(start_cell)
            else:
                matrix = PrimGenerator(cell_rows, cell_cols, self._rng).generate(start_cell)
            elapsed = time.perf_counter() - t0

            end = (full_rows - 1, full_cols - 1)
            if end == snapped:
                end = (0, 0)
            return {
                "success": True,
                "algorithm": name,
                "maze_matrix": np.asarray(matrix, dtype=np.uint8),
                "start_point": [int(snapped[0]), int(snapped[1])],
                "end_point": [int(end[0]), int(end[1])],
                "generation_time": float(elapsed),
                "error": None,
            }
        except ValueError as exc:
            return _failure(name, str(exc))

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove up to wall_count interior walls while keeping connectivity.

        Only interior walls with at least two open orthogonal neighbours are
        candidates. Each removal is kept only if the number of connected open
        regions does not increase. Returns a new uint8 ndarray.

        Raises ValueError on invalid input.
        """
        grid = validate_grid(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        wall_count = int(wall_count)
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        result = grid.copy()
        self.last_removed_count = 0
        if wall_count == 0:
            return result

        walls_before = int(np.count_nonzero(result == 1))
        rows, cols = result.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] == 1:
                    open_neighbors = sum(
                        1 for dr, dc in DIRECTIONS if result[r + dr, c + dc] == 0)
                    if open_neighbors >= 2:
                        candidates.append((r, c))
        self._rng.shuffle(candidates)

        components_before = count_components(free_mask(result))
        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            result[r, c] = 0
            if count_components(free_mask(result)) > components_before:
                result[r, c] = 1
                continue
            removed += 1

        walls_after = int(np.count_nonzero(result == 1))
        if walls_after != walls_before - removed:
            raise RuntimeError("wall removal verification failed")
        self.last_removed_count = removed
        return result
