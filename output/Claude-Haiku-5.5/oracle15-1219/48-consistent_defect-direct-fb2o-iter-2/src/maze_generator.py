"""Maze generation facade: DFS/PRIM generation and wall removal."""

import random
from time import perf_counter

import numpy as np

from algorithms.dfs_generator import generate_dfs
from algorithms.grid_utils import (
    cell_grid_shape,
    cell_start_for_point,
    cell_to_matrix,
    connect_point,
    count_components,
    farthest_cell,
    normalize_algorithm_name,
    parse_point,
    parse_size,
    validate_maze_array,
)
from algorithms.prim_generator import generate_prim
from config import (
    DEFAULT_DFS_START,
    DEFAULT_PRIM_START,
    PATH,
    SUPPORTED_GENERATORS,
    WALL,
)


def _find_removable_walls(maze):
    """Return interior walls lying between two open cells in a straight line."""
    rows, cols = maze.shape
    if rows < 3 or cols < 3:
        return []
    inner = maze[1:-1, 1:-1]
    up = maze[:-2, 1:-1]
    down = maze[2:, 1:-1]
    left = maze[1:-1, :-2]
    right = maze[1:-1, 2:]
    mask = (inner == WALL) & (
        ((up == PATH) & (down == PATH)) | ((left == PATH) & (right == PATH))
    )
    rows_idx, cols_idx = np.nonzero(mask)
    return [(int(r) + 1, int(c) + 1) for r, c in zip(rows_idx, cols_idx)]


class MazeGenerator:
    """Generates mazes with DFS or PRIM and performs wall removal."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) matrix dimensions.
            start_point: [row, col] start; defaults to [0,0] (DFS) or [1,1] (PRIM).
            seed: optional random seed for reproducibility.

        Returns:
            dict with success, error, maze_matrix, start_point, end_point,
            generation_time, algorithm and size. On failure maze_matrix and
            the points are None and error describes the problem.
        """
        name = None
        try:
            name = normalize_algorithm_name(algorithm, SUPPORTED_GENERATORS)
            rows, cols = parse_size(size)

            if start_point is None:
                default = DEFAULT_DFS_START if name == "dfs" else DEFAULT_PRIM_START
                if default[0] >= rows or default[1] >= cols:
                    default = (0, 0)
                start_point = default
            start = parse_point(start_point, (rows, cols), "start_point")

            rng = random.Random(seed) if seed is not None else self._rng
            start_cell = cell_start_for_point(start, cell_grid_shape(rows, cols))

            t0 = perf_counter()
            if name == "dfs":
                matrix = generate_dfs(rows, cols, start_cell, rng)
            else:
                matrix = generate_prim(rows, cols, start_cell, rng)
            connect_point(matrix, start, cell_to_matrix(start_cell))
            end, _ = farthest_cell(matrix, start)
            elapsed = perf_counter() - t0

            return {
                "success": True,
                "error": None,
                "maze_matrix": matrix,
                "start_point": [int(start[0]), int(start[1])],
                "end_point": [int(end[0]), int(end[1])],
                "generation_time": float(elapsed),
                "algorithm": name,
                "size": [rows, cols],
            }
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "algorithm": name,
                "size": None,
            }

    def remove_walls(self, maze_matrix, wall_count):
        """Remove up to wall_count walls lying between two adjacent path cells.

        Removing such a wall only adds an edge, so connectivity is preserved;
        the component count is nevertheless verified after removal.

        Args:
            maze_matrix: 2D numpy array of 0 (path) and 1 (wall).
            wall_count: non-negative number of walls to remove.

        Returns:
            New numpy.ndarray with the same dtype and shape as the input.

        Raises:
            TypeError / ValueError for invalid input.
        """
        maze = validate_maze_array(maze_matrix)
        if (
            isinstance(wall_count, bool)
            or not isinstance(wall_count, (int, np.integer))
            or wall_count < 0
        ):
            raise ValueError("wall_count must be a non-negative integer")

        result = np.array(maze, copy=True)
        candidates = _find_removable_walls(result)
        if not candidates or wall_count == 0:
            return result

        count = min(int(wall_count), len(candidates))
        chosen = self._rng.sample(candidates, count)
        before = count_components(result)
        for row, col in chosen:
            result[row, col] = PATH

        if count_components(result) > before:
            # Defensive fallback: apply removals one by one, keeping only safe ones.
            result = np.array(maze, copy=True)
            for row, col in chosen:
                trial_before = count_components(result)
                result[row, col] = PATH
                if count_components(result) > trial_before:
                    result[row, col] = WALL
        return result
