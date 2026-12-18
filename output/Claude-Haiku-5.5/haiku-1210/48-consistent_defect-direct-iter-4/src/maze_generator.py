"""High-level maze generation facade and wall post-processing."""

import random
import time

import numpy as np

from algorithms import dfs_generator, prim_generator
from algorithms.grid import (
    check_maze_matrix,
    count_open_components,
    normalize_point,
)
from config import DEFAULT_START_POINTS, PATH_VALUE, SUPPORTED_GENERATORS, WALL_VALUE


def _parse_size(size):
    """Return (rows, cols) from an int or a (rows, cols) pair."""
    if isinstance(size, bool):
        raise TypeError("size must be an int or a (rows, cols) pair, not bool")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        values = []
        for value in size:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise TypeError(f"size values must be integers, got {value!r}")
            values.append(int(value))
        rows, cols = values
    else:
        raise TypeError("size must be an int or a (rows, cols) pair")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got {(rows, cols)}")
    return rows, cols


class MazeGenerator:
    """Generates mazes and post-processes them by removing walls."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or (rows, cols).
            start_point: optional [row, col]; defaults to [0,0] for DFS and [1,1] for PRIM.

        Returns:
            dict with success, algorithm, size, maze_matrix, start_point, end_point,
            generation_time and error. On failure success is False and error explains why.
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
        try:
            if not isinstance(algorithm, str):
                raise TypeError("algorithm must be a string: 'dfs' or 'prim'")
            algo = algorithm.strip().lower()
            if algo not in SUPPORTED_GENERATORS:
                raise ValueError(
                    f"unsupported algorithm '{algorithm}'; choose from {SUPPORTED_GENERATORS}"
                )
            rows, cols = _parse_size(size)
            result["size"] = [rows, cols]
            raw_start = DEFAULT_START_POINTS[algo] if start_point is None else start_point
            start = normalize_point(raw_start, (rows, cols), "start_point")

            t0 = time.perf_counter()
            if algo == "dfs":
                maze, end = dfs_generator.generate(rows, cols, start, self._rng)
            else:
                maze, end = prim_generator.generate(rows, cols, start, self._rng)
            elapsed = time.perf_counter() - t0
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        result.update(
            success=True,
            algorithm=algo,
            maze_matrix=maze,
            start_point=start,
            end_point=end,
            generation_time=elapsed,
        )
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly open walls that separate two adjacent path cells.

        Args:
            maze_matrix: 2-D matrix with 0 = path and 1 = wall.
            wall_count: number of eligible walls to remove.

        Returns:
            numpy.ndarray (uint8) with the selected walls turned into paths.

        Raises:
            TypeError / ValueError for invalid inputs.
        """
        grid = check_maze_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must not be negative")

        rows, cols = grid.shape
        candidates = []
        for row in range(rows):
            for col in range(cols):
                if grid[row, col] != WALL_VALUE:
                    continue
                horizontal = (
                    0 < col < cols - 1
                    and grid[row, col - 1] == PATH_VALUE
                    and grid[row, col + 1] == PATH_VALUE
                )
                vertical = (
                    0 < row < rows - 1
                    and grid[row - 1, col] == PATH_VALUE
                    and grid[row + 1, col] == PATH_VALUE
                )
                if horizontal or vertical:
                    candidates.append((row, col))

        count = min(int(wall_count), len(candidates))
        chosen = self._rng.sample(candidates, count)

        result = grid.copy()
        components_before = count_open_components(grid)
        for row, col in chosen:
            result[row, col] = PATH_VALUE
        # Verify connectivity: opening walls must never split the path cells.
        if count_open_components(result) > components_before:
            return grid.copy()
        return result
