"""Maze generation facade and wall-removal post-processing."""

import numbers
import random
import time

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    WALL_VALUE,
    check_maze,
    count_components,
    normalize_point,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import (
    ALGORITHM_ALIASES,
    DFS_DEFAULT_START,
    MAX_MAZE_CELLS,
    PRIM_DEFAULT_START,
    SUPPORTED_GENERATORS,
)

_DEFAULT_STARTS = {"dfs": DFS_DEFAULT_START, "prim": PRIM_DEFAULT_START}


def normalize_generator_name(name):
    """Return the canonical generator name or None if unsupported."""
    if not isinstance(name, str):
        return None
    key = name.strip().lower()
    key = ALGORITHM_ALIASES.get(key, key)
    return key if key in SUPPORTED_GENERATORS else None


def parse_size(size):
    """Parse ``size`` (int or (rows, cols)) into a shape tuple.

    Returns:
        ((rows, cols), error)
    """
    if isinstance(size, bool):
        return None, "size must be an integer or a (rows, cols) pair"
    if isinstance(size, numbers.Integral):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple)) and len(size) == 2:
        values = []
        for value in size:
            if isinstance(value, bool) or not isinstance(value, numbers.Integral):
                return None, "size entries must be integers"
            values.append(int(value))
        rows, cols = values
    else:
        return None, "size must be an integer or a (rows, cols) pair"
    if rows < 1 or cols < 1:
        return None, f"size must be positive, got ({rows}, {cols})"
    if rows * cols > MAX_MAZE_CELLS:
        return None, (
            f"size ({rows}, {cols}) exceeds the maximum of {MAX_MAZE_CELLS} entries"
        )
    return (rows, cols), None


class MazeGenerator:
    """Generates mazes and performs wall-removal post-processing."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: [row, col]; defaults depend on algorithm.
                The start is snapped down to the nearest cell position
                (even row and column); the snapped value is returned.
            seed: optional random seed for reproducibility.

        Returns:
            dict with success, maze_matrix, start_point, end_point,
            generation_time, algorithm, size and error.
        """
        result = {
            "success": False,
            "algorithm": algorithm,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": None,
        }
        name = normalize_generator_name(algorithm)
        if name is None:
            result["error"] = (
                f"unsupported algorithm {algorithm!r}; choose from {', '.join(SUPPORTED_GENERATORS)}"
            )
            return result

        shape, error = parse_size(size)
        if error:
            result["error"] = error
            return result
        rows, cols = shape
        result["size"] = [rows, cols]

        if start_point is None:
            d_row, d_col = _DEFAULT_STARTS[name]
            start_point = (min(d_row, rows - 1), min(d_col, cols - 1))
        start, error = normalize_point(start_point, shape, "start_point")
        if error:
            result["error"] = error
            return result

        cell_start = (start[0] - start[0] % 2, start[1] - start[1] % 2)
        rng = random.Random(seed) if seed is not None else self._rng
        try:
            t0 = time.perf_counter()
            if name == "dfs":
                maze, _ = generate_dfs_maze(rows, cols, cell_start, rng)
            else:
                maze = generate_prim_maze(rows, cols, cell_start, rng)
            elapsed = time.perf_counter() - t0
        except Exception as exc:  # defensive: never crash the caller
            result["error"] = f"generation failed: {exc}"
            return result

        end_cell = (2 * ((rows - 1) // 2), 2 * ((cols - 1) // 2))
        result.update(
            success=True,
            maze_matrix=maze,
            start_point=[cell_start[0], cell_start[1]],
            end_point=[end_cell[0], end_cell[1]],
            generation_time=elapsed,
        )
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Remove ``wall_count`` walls that lie between two opposite path cells.

        Only interior walls with passable cells on opposite sides are eligible,
        so removing them never disconnects the maze. Connectivity is verified
        after removal; the original matrix is returned if verification fails.

        Returns:
            numpy.ndarray with the same dtype as the input.

        Raises:
            ValueError for invalid matrices or wall counts.
        """
        if (
            isinstance(wall_count, bool)
            or not isinstance(wall_count, numbers.Integral)
            or wall_count < 0
        ):
            raise ValueError("wall_count must be a non-negative integer")
        grid, errors = check_maze(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))

        original = np.array(grid, copy=True)
        work = original.copy()
        rows, cols = work.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if work[r, c] != WALL_VALUE:
                    continue
                vertical = work[r - 1, c] == PATH_VALUE and work[r + 1, c] == PATH_VALUE
                horizontal = work[r, c - 1] == PATH_VALUE and work[r, c + 1] == PATH_VALUE
                if vertical or horizontal:
                    candidates.append((r, c))

        count = min(int(wall_count), len(candidates))
        for r, c in self._rng.sample(candidates, count):
            work[r, c] = PATH_VALUE

        if count_components(work) > count_components(original):
            return original
        return work
