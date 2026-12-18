"""High-level maze generation interface.

Provides MazeGenerator for generating mazes with DFS or PRIM and for
post-processing mazes by removing walls while preserving connectivity.
"""

import numbers
import random
import time

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from algorithms.search_utils import farthest_cell
from config import DEFAULT_START_POINT, MIN_MAZE_SIZE, PATH_VALUE, WALL_VALUE
from maze_validator import count_components, normalize_matrix, normalize_point

_GENERATORS = {
    "dfs": generate_dfs_maze,
    "prim": generate_prim_maze,
}


def _is_integer(value):
    return isinstance(value, (numbers.Integral, np.integer)) and not isinstance(
        value, (bool, np.bool_)
    )


def _normalize_size(size):
    """Return ((rows, cols), None) or (None, error).

    rows/cols are the requested matrix dimensions; the output matrix always
    has exactly this shape. Internally a cell grid of odd dimensions is
    generated and wall-padded if a requested dimension is even.
    """
    if _is_integer(size):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)):
        try:
            items = list(size)
        except TypeError:
            return None, "size must be an integer or a (rows, cols) pair"
        if len(items) != 2 or not all(_is_integer(v) for v in items):
            return None, "size must be an integer or a (rows, cols) pair of integers"
        rows, cols = int(items[0]), int(items[1])
    else:
        return None, "size must be an integer or a (rows, cols) pair"
    if rows < 0 or cols < 0:
        return None, "size must not be negative"
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        return None, f"size must be at least {MIN_MAZE_SIZE} in each dimension"
    return (rows, cols), None


def _snap_to_cell(value, limit):
    """Move a coordinate onto an odd (cell-centre) index inside [0, limit)."""
    if value % 2 == 1:
        return value
    if value + 1 < limit:
        return value + 1
    return value - 1


def _open_entrance(maze_map, start, target):
    """Open the start cell and an L-shaped corridor to the target cell.

    Only opens cells, so connectivity can only be preserved or improved.
    """
    r, c = start
    tr, tc = target
    maze_map[r, c] = PATH_VALUE
    while r != tr:
        r += 1 if tr > r else -1
        maze_map[r, c] = PATH_VALUE
    while c != tc:
        c += 1 if tc > c else -1
        maze_map[r, c] = PATH_VALUE


def _error_result(algorithm, message):
    return {
        "success": False,
        "error": message,
        "algorithm": algorithm,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
        "size": None,
        "statistics": None,
    }


class MazeGenerator:
    """Generates and post-processes mazes."""

    def __init__(self, seed=None):
        """Create a generator; ``seed`` makes results reproducible."""
        self._seed = seed
        self.last_error = None

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim" (case-insensitive).
            size: int, or (rows, cols) pair. The returned matrix has exactly
                this shape. Even dimensions are padded with a wall row/column.
            start_point: [row, col] in matrix coordinates; defaults to [0, 0].
                The requested start is always open in the returned maze. If it
                is not a cell centre, a short corridor connects it to the
                nearest cell centre.
            seed: optional random seed overriding the constructor seed.

        Returns:
            dict with keys success, error, algorithm, maze_matrix (uint8,
            0 = path, 1 = wall), start_point, end_point ([row, col] lists),
            generation_time (seconds), size and statistics.
        """
        algo_name = algorithm.lower().strip() if isinstance(algorithm, str) else None
        if algo_name not in _GENERATORS:
            return _error_result(
                algorithm,
                f"unsupported generation algorithm {algorithm!r}; "
                f"choose from {sorted(_GENERATORS)}",
            )

        requested, err = _normalize_size(size)
        if err:
            return _error_result(algo_name, err)
        req_rows, req_cols = requested
        # Odd cell-grid dimensions actually carved.
        height = 2 * ((req_rows - 1) // 2) + 1
        width = 2 * ((req_cols - 1) // 2) + 1

        start_req = DEFAULT_START_POINT if start_point is None else start_point
        start, err = normalize_point(start_req, (height, width), "start_point")
        if err:
            return _error_result(algo_name, err)

        sr = _snap_to_cell(start[0], height)
        sc = _snap_to_cell(start[1], width)
        cells_h = (height - 1) // 2
        cells_w = (width - 1) // 2
        start_cell = ((sr - 1) // 2, (sc - 1) // 2)

        effective_seed = seed if seed is not None else self._seed
        rng = random.Random(effective_seed)

        t0 = time.perf_counter()
        carved = _GENERATORS[algo_name](cells_h, cells_w, start_cell, rng)
        elapsed = time.perf_counter() - t0

        if (height, width) == (req_rows, req_cols):
            maze_map = carved
        else:
            maze_map = np.full((req_rows, req_cols), WALL_VALUE, dtype=np.uint8)
            maze_map[:height, :width] = carved

        if (sr, sc) != (start[0], start[1]):
            _open_entrance(maze_map, (start[0], start[1]), (sr, sc))

        grid = (maze_map == PATH_VALUE).tolist()
        end_cell, _ = farthest_cell(grid, (start[0], start[1]))
        open_cells = int(np.count_nonzero(maze_map == PATH_VALUE))

        return {
            "success": True,
            "error": None,
            "algorithm": algo_name,
            "maze_matrix": maze_map,
            "start_point": [int(start[0]), int(start[1])],
            "end_point": [int(end_cell[0]), int(end_cell[1])],
            "generation_time": elapsed,
            "size": [req_rows, req_cols],
            "statistics": {
                "cells": cells_h * cells_w,
                "open_cells": open_cells,
                "wall_cells": int(maze_map.size - open_cells),
            },
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls to create loops.

        Interior walls are ranked as candidates: walls that lie between two
        open cells in a straight line (creating loops) come first, followed by
        walls touching at least two open cells, then walls touching one. The
        outer border is never opened. Up to ``wall_count`` walls are removed.
        Opening walls never disconnects a maze; the number of connected
        regions is verified and the original is returned if it ever increases.

        Never raises for bad input. On invalid input the function returns an
        unchanged copy of the maze (an empty uint8 array if the matrix itself
        is unusable) and stores the reason in ``self.last_error``.

        Returns:
            A new uint8 numpy array with the walls removed.
        """
        self.last_error = None
        arr, err = normalize_matrix(maze_matrix)
        if err:
            self.last_error = err
            return np.zeros((0, 0), dtype=np.uint8)
        if not _is_integer(wall_count):
            self.last_error = "wall_count must be an integer"
            return arr.copy()
        wall_count = int(wall_count)
        if wall_count < 0:
            self.last_error = "wall_count must be non-negative"
            return arr.copy()

        effective_seed = seed if seed is not None else self._seed
        rng = random.Random(effective_seed)

        rows, cols = arr.shape
        components_before = count_components(arr)
        result = arr.copy()

        loop_candidates = []
        strong_candidates = []
        weak_candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] != WALL_VALUE:
                    continue
                up = result[r - 1, c] == PATH_VALUE
                down = result[r + 1, c] == PATH_VALUE
                left = result[r, c - 1] == PATH_VALUE
                right = result[r, c + 1] == PATH_VALUE
                open_count = int(up) + int(down) + int(left) + int(right)
                if (up and down) or (left and right):
                    loop_candidates.append((r, c))
                elif open_count >= 2:
                    strong_candidates.append((r, c))
                elif open_count == 1:
                    weak_candidates.append((r, c))

        rng.shuffle(loop_candidates)
        rng.shuffle(strong_candidates)
        rng.shuffle(weak_candidates)
        candidates = loop_candidates + strong_candidates + weak_candidates
        to_remove = candidates[:wall_count]
        for r, c in to_remove:
            result[r, c] = PATH_VALUE

        if count_components(result) > components_before:
            # Opening walls should never disconnect; fall back to the original.
            result = arr.copy()
        return result
