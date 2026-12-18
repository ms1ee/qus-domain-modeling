"""Maze generation facade and wall-removal post-processing."""

import random
import time
import warnings

import numpy as np

from algorithms.common import (
    count_path_components,
    is_int_value,
    normalize_algorithm,
    normalize_point,
    normalize_size,
    validate_grid,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import DEFAULT_START_POINT, DIRECTIONS, GENERATOR_ALGORITHMS


class MazeGenerator:
    """Generate perfect mazes and post-process them."""

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Parameters
        ----------
        algorithm : str
            "dfs" or "prim".
        size : int or [rows, cols]
            Matrix dimensions. Even values are rounded up to odd.
        start_point : [row, col], optional
            Starting coordinate, default [0, 0]. It is snapped to the nearest
            cell (even row and column).
        seed : int, optional
            Seed for reproducible generation.

        Returns
        -------
        dict with keys success, maze_matrix (uint8 ndarray), start_point,
        end_point, generation_time (seconds), algorithm, size and error.
        On failure maze_matrix is None and error holds the message.
        """
        result = {
            "success": False,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "size": None,
            "error": None,
        }
        try:
            name = normalize_algorithm(algorithm, GENERATOR_ALGORITHMS)
            rows, cols = normalize_size(size)
            requested = DEFAULT_START_POINT if start_point is None else start_point
            start = normalize_point(requested, (rows, cols), "start_point")
            snapped = (2 * (start[0] // 2), 2 * (start[1] // 2))
            rng = random.Random(seed)

            t_begin = time.perf_counter()
            if name == "dfs":
                maze, _ = generate_dfs_maze(rows, cols, snapped, rng)
            else:
                maze, _ = generate_prim_maze(rows, cols, snapped, rng)
            elapsed = time.perf_counter() - t_begin

            end = (rows - 1, cols - 1)
            result.update(
                {
                    "success": True,
                    "maze_matrix": maze,
                    "start_point": [snapped[0], snapped[1]],
                    "end_point": [end[0], end[1]],
                    "generation_time": elapsed,
                    "algorithm": name,
                    "size": [rows, cols],
                }
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove wall_count interior walls to create extra passages.

        Only walls with at least two open neighbours are eligible, so each
        removal creates a new connection without isolating any cell. The
        number of path regions is verified before and after removal.

        Returns a new uint8 matrix. Raises ValueError or TypeError on
        invalid input.
        """
        grid = validate_grid(maze_matrix)
        if not is_int_value(wall_count) or wall_count < 0:
            raise ValueError(f"wall_count must be a non-negative integer, got {wall_count!r}")

        result = grid.astype(np.uint8, copy=True)
        rows, cols = result.shape
        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if result[row, col] == 1:
                    open_neighbors = sum(
                        1 for d_row, d_col in DIRECTIONS if result[row + d_row, col + d_col] == 0
                    )
                    if open_neighbors >= 2:
                        candidates.append((row, col))

        rng = random.Random(seed)
        rng.shuffle(candidates)
        selected = candidates[: int(wall_count)]
        if wall_count > len(candidates):
            warnings.warn(
                f"only {len(candidates)} removable walls available; requested {wall_count}"
            )

        before = count_path_components(result)
        for row, col in selected:
            result[row, col] = 0
        after = count_path_components(result)
        if after > before:
            raise RuntimeError("wall removal broke maze connectivity")
        return result
