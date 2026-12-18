"""Maze generation facade and wall-removal post-processing."""

import numbers
import random

import numpy as np

from algorithms.common import (
    build_generation_failure,
    check_maze_matrix,
    open_cells_connected,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import PATH, SUPPORTED_GENERATORS, WALL


def _removable_wall_candidates(maze):
    """Return interior walls that would connect open cells when removed.

    Preferred candidates have open cells on two opposite sides (creating loops).
    If none exist, interior walls with at least one open neighbour are used.
    """
    rows, cols = maze.shape
    preferred = []
    fallback = []
    for r in range(1, rows - 1):
        for c in range(1, cols - 1):
            if maze[r, c] != WALL:
                continue
            vertical = maze[r - 1, c] == PATH and maze[r + 1, c] == PATH
            horizontal = maze[r, c - 1] == PATH and maze[r, c + 1] == PATH
            if vertical or horizontal:
                preferred.append((r, c))
            elif (
                maze[r - 1, c] == PATH
                or maze[r + 1, c] == PATH
                or maze[r, c - 1] == PATH
                or maze[r, c + 1] == PATH
            ):
                fallback.append((r, c))
    return preferred if preferred else fallback


class MazeGenerator:
    """Generate mazes and post-process them."""

    def __init__(self):
        self.supported_algorithms = SUPPORTED_GENERATORS

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze using the requested algorithm.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) maze dimensions.
            start_point: [row, col] starting point, default [0, 0].
            seed: Optional random seed.

        Returns:
            dict with keys success, algorithm, maze_matrix (numpy.ndarray uint8),
            start_point, end_point, generation_time, statistics and error.
        """
        if not isinstance(algorithm, str):
            return build_generation_failure(str(algorithm), "algorithm must be a string")
        name = algorithm.strip().lower()
        if name == "dfs":
            return generate_dfs_maze(size, start_point, seed)
        if name == "prim":
            return generate_prim_maze(size, start_point, seed)
        return build_generation_failure(
            algorithm,
            f"Unsupported generation algorithm '{algorithm}'; choose from {list(SUPPORTED_GENERATORS)}",
        )

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls and verify connectivity.

        Args:
            maze_matrix: Original maze matrix.
            wall_count: Number of walls to remove (capped by the number of candidates).
            seed: Optional random seed.

        Returns:
            numpy.ndarray (uint8) with the walls removed.

        Raises:
            ValueError: On invalid input, disconnected input maze, or when walls
                were requested but none could be removed.
        """
        maze = check_maze_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, numbers.Integral):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        result = maze.copy()
        if wall_count == 0:
            return result
        if not open_cells_connected(maze):
            raise ValueError("Original maze is not connected; wall removal requires a connected maze")

        candidates = _removable_wall_candidates(result)
        if not candidates:
            raise ValueError("No removable walls available in the maze")

        rng = random.Random(seed)
        chosen = rng.sample(candidates, min(int(wall_count), len(candidates)))
        walls_before = int(np.count_nonzero(result == WALL))
        for r, c in chosen:
            result[r, c] = PATH
        walls_after = int(np.count_nonzero(result == WALL))

        if walls_before - walls_after != len(chosen):
            raise ValueError("Wall removal verification failed: wall count mismatch")
        if not open_cells_connected(result):
            raise ValueError("Wall removal produced a disconnected maze")
        return result
