"""Maze generation facade and wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    cell_grid_shape,
    count_open_components,
    ensure_maze_array,
    normalize_point,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import DEFAULT_START_POINT, GENERATOR_ALGORITHMS, MAX_MAZE_DIMENSION


def _as_int(value, name):
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f"{name} must be an integer, got bool")
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return int(value)
    raise ValueError(f"{name} must be an integer, got {value!r}")


def parse_size(size):
    """Parse a maze size given as an int (square) or a (rows, cols) pair.

    Raises:
        ValueError: For non-integer, non-positive or oversized dimensions.
    """
    if isinstance(size, (list, tuple, np.ndarray)) and np.ndim(size) == 1:
        if len(size) != 2:
            raise ValueError("size must be an integer or a (rows, cols) pair")
        rows = _as_int(size[0], "maze rows")
        cols = _as_int(size[1], "maze cols")
    else:
        rows = cols = _as_int(size, "maze size")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze dimensions must be positive, got ({rows}, {cols})")
    if rows > MAX_MAZE_DIMENSION or cols > MAX_MAZE_DIMENSION:
        raise ValueError(
            f"maze dimensions must not exceed {MAX_MAZE_DIMENSION}, got ({rows}, {cols})"
        )
    return rows, cols


class MazeGenerator:
    """Generate perfect mazes and post-process them by removing walls."""

    def __init__(self):
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: Maze side length (int) or (rows, cols) pair; must be positive.
            start_point: [row, col] carving start (default [0, 0]). Coordinates
                inside a wall position are snapped down to the enclosing cell
                (even indices), and the snapped value is returned.
            seed: Optional integer seed for reproducible mazes.

        Returns:
            dict with keys: success, error, algorithm, maze_matrix (uint8 ndarray),
            start_point ([row, col]), end_point ([row, col]), size, generation_time
            (seconds), is_connected.
        """
        name = str(algorithm).strip().lower() if algorithm is not None else ""
        try:
            if name not in GENERATOR_ALGORITHMS:
                raise ValueError(
                    f"unsupported generation algorithm '{algorithm}'; choose from dfs, prim"
                )
            rows, cols = parse_size(size)
            raw_start = DEFAULT_START_POINT if start_point is None else start_point
            start = normalize_point(raw_start, "start point")
            if not (0 <= start[0] < rows and 0 <= start[1] < cols):
                raise ValueError(
                    f"start point {list(start)} is out of bounds for maze of size ({rows}, {cols})"
                )
            start_cell = (start[0] // 2, start[1] // 2)
            aligned_start = [2 * start_cell[0], 2 * start_cell[1]]
            rng = random.Random(seed)

            began = time.perf_counter()
            if name == "dfs":
                maze = generate_dfs_maze(rows, cols, start_cell, rng)
            else:
                maze = generate_prim_maze(rows, cols, start_cell, rng)
            elapsed = time.perf_counter() - began
        except ValueError as exc:
            return self._failure(name, str(exc))

        cell_rows, cell_cols = cell_grid_shape(rows, cols)
        end_point = [2 * (cell_rows - 1), 2 * (cell_cols - 1)]
        grid = (maze == PATH_VALUE).tolist()
        is_connected = count_open_components(grid, rows, cols) == 1
        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": aligned_start,
            "end_point": end_point,
            "size": [rows, cols],
            "generation_time": elapsed,
            "is_connected": is_connected,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly open a number of interior walls.

        Removing a wall (1 -> 0) can only add connections, so connectivity is
        preserved; the component count is re-verified after removal.

        Args:
            maze_matrix: Original maze matrix (0 = path, 1 = wall).
            wall_count: Number of walls to remove (clamped to available walls).

        Returns:
            numpy.ndarray: New uint8 maze matrix with walls removed.

        Raises:
            ValueError: For an invalid maze, negative or non-integer wall_count,
                or if connectivity would be broken.
        """
        maze = ensure_maze_array(maze_matrix)
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(
            wall_count, (int, np.integer)
        ):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = maze.shape
        components_before = count_open_components(
            (maze == PATH_VALUE).tolist(), rows, cols
        )
        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if maze[r, c] == 1
        ]
        count = min(int(wall_count), len(candidates))
        chosen = random.sample(candidates, count) if count else []

        result = maze.copy()
        for r, c in chosen:
            result[r, c] = PATH_VALUE

        components_after = count_open_components(
            (result == PATH_VALUE).tolist(), rows, cols
        )
        if components_after > components_before:
            raise ValueError("wall removal broke maze connectivity")
        self.last_removed_count = count
        return result

    @staticmethod
    def _failure(name, message):
        return {
            "success": False,
            "error": message,
            "algorithm": name,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "size": None,
            "generation_time": 0.0,
            "is_connected": False,
        }
