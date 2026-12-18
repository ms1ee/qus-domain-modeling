"""Maze generation facade and post-processing (wall removal)."""

import random

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    WALL_VALUE,
    connected_components,
    error_generation_result,
    validate_maze,
)
from algorithms.dfs_generator import generate_dfs
from algorithms.prim_generator import generate_prim
from config import DEFAULT_START_POINT

GENERATORS = {"dfs": generate_dfs, "prim": generate_prim}
OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class MazeGenerator:
    """Generates mazes with a selected algorithm and post-processes them."""

    def __init__(self):
        self.last_removed_count = 0
        self.last_connectivity_verified = None

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: optional [row, col] start (default [0, 0]).
            seed: optional random seed.

        Returns:
            dict with keys success, error, maze_matrix (uint8 ndarray of 0/1),
            start_point, end_point, generation_time, size and statistics.
        """
        if not isinstance(algorithm, str) or algorithm.strip().lower() not in GENERATORS:
            return error_generation_result(
                str(algorithm),
                f"unsupported generation algorithm {algorithm!r}; "
                f"choose from {list(GENERATORS)}",
            )
        key = algorithm.strip().lower()
        if start_point is None:
            start_point = DEFAULT_START_POINT
        try:
            return GENERATORS[key](size, start_point=start_point, seed=seed)
        except Exception as exc:  # defensive: never crash the caller
            return error_generation_result(key, f"unexpected error during generation: {exc}")

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls while keeping the maze connected.

        A wall is only opened when at least one of its neighbours is already open.
        Opening such a wall never increases the number of connected open regions,
        so connectivity is preserved; the component count is verified afterwards.

        Args:
            maze_matrix: original maze matrix (0 = open, 1 = wall).
            wall_count: number of walls to try to remove (non-negative int).
            seed: optional random seed.

        Returns:
            numpy.ndarray: optimized maze matrix (uint8).

        Raises:
            TypeError / ValueError: for invalid inputs, with a descriptive message.
        """
        maze = validate_maze(maze_matrix)
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(
            wall_count, (int, np.integer)
        ):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        rows, cols = maze.shape
        result = maze.copy()
        _, components_before = connected_components(result)

        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if result[r, c] == WALL_VALUE
        ]
        rng = random.Random(seed)
        rng.shuffle(candidates)

        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            has_open_neighbor = any(
                0 <= r + dr < rows and 0 <= c + dc < cols and result[r + dr, c + dc] == PATH_VALUE
                for dr, dc in OFFSETS
            )
            if not has_open_neighbor:
                continue
            result[r, c] = PATH_VALUE
            removed += 1

        _, components_after = connected_components(result)
        self.last_removed_count = removed
        self.last_connectivity_verified = components_after <= components_before
        return result
