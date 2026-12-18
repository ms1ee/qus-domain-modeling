"""Maze generation facade and post-processing (wall removal)."""

import random

import numpy as np

from algorithms.common import (
    check_maze_matrix,
    count_open_components,
    normalize_name,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import (
    DFS_DEFAULT_START,
    PATH_VALUE,
    PRIM_DEFAULT_START,
    SUPPORTED_GENERATORS,
    WALL_VALUE,
)


class MazeGenerator:
    """Generates mazes with DFS or PRIM and post-processes them."""

    def __init__(self):
        self._generators = {
            "dfs": DFSGenerator(),
            "prim": PrimGenerator(),
        }

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or [height, width].
            start_point: optional [row, col]; defaults to [0,0] (DFS) or [1,1] (PRIM).
            seed: optional random seed.

        Returns:
            dict with success, algorithm, maze_matrix, start_point, end_point,
            generation_time and error (None when successful).
        """
        result = {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": None,
        }
        try:
            name = normalize_name(algorithm, SUPPORTED_GENERATORS, "algorithm")
            default = DFS_DEFAULT_START if name == "dfs" else PRIM_DEFAULT_START
            point = default if start_point is None else start_point
            generated = self._generators[name].generate(size, point, seed)
        except (TypeError, ValueError, IndexError) as exc:
            result["error"] = str(exc)
            return result
        result.update(
            success=True,
            algorithm=name,
            maze_matrix=generated["maze_matrix"],
            start_point=generated["start_point"],
            end_point=generated["end_point"],
            generation_time=generated["generation_time"],
        )
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove walls that lie between two adjacent path cells.

        Exactly min(wall_count, available candidates) walls are removed. Removing walls
        cannot disconnect the maze; connectivity is verified and the original matrix is
        returned if verification ever fails.

        Returns:
            numpy.ndarray with the same shape and dtype as the input.

        Raises:
            TypeError / ValueError for invalid inputs.
        """
        maze = check_maze_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        result = maze.copy()
        if result.shape[0] < 3 or result.shape[1] < 3:
            return result

        interior_walls = result[1:-1, 1:-1] == WALL_VALUE
        vertical_pass = (result[:-2, 1:-1] == PATH_VALUE) & (result[2:, 1:-1] == PATH_VALUE)
        horizontal_pass = (result[1:-1, :-2] == PATH_VALUE) & (result[1:-1, 2:] == PATH_VALUE)
        mask = interior_walls & (vertical_pass | horizontal_pass)
        candidates = (np.argwhere(mask) + 1).tolist()

        rng = random.Random(seed)
        count = min(int(wall_count), len(candidates))
        chosen = rng.sample(candidates, count) if count > 0 else []

        before = count_open_components(maze)
        for row, col in chosen:
            result[row, col] = PATH_VALUE
        if count_open_components(result) > before:
            return maze.copy()
        return result
