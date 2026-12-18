"""Maze generation facade and wall-removal post-processing."""

import random

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    PATH_VALUE,
    WALL_VALUE,
    generation_failure,
    prepare_maze,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator


class MazeGenerator:
    """Generate mazes with DFS or PRIM and post-process them.

    Maze convention: 0 is a path cell, 1 is a wall cell.
    """

    ALGORITHMS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self):
        self.generation_time = 0.0
        self.last_algorithm = None

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, columns).
            start_point: optional [row, column]. Defaults to [0,0] for DFS
                and [1,1] for PRIM.
            seed: optional random seed for reproducible output.

        Returns:
            dict with keys success, error, maze_matrix, start_point,
            end_point, generation_time and algorithm.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in self.ALGORITHMS:
            result = generation_failure(
                f"unsupported algorithm '{algorithm}'; choose 'dfs' or 'prim'"
            )
        else:
            generator = self.ALGORITHMS[name]()
            result = generator.generate(size, start_point, seed=seed)
            self.generation_time = result.get("generation_time", 0.0)
        self.last_algorithm = name
        result["algorithm"] = name
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove a number of walls that sit between two path cells.

        A wall is a candidate when it has path cells on opposite sides
        (left and right, or above and below). Removing such walls never
        disconnects the maze. The requested number is removed, or fewer if
        there are not enough candidates.

        Args:
            maze_matrix: maze with 0 for paths and 1 for walls.
            wall_count: number of walls to remove (non-negative int).
            seed: optional random seed.

        Returns:
            numpy.ndarray: optimized maze of the same dtype and shape.

        Raises:
            TypeError, ValueError: for invalid inputs.
        """
        if isinstance(wall_count, bool) or not isinstance(
            wall_count, (int, np.integer)
        ):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must not be negative")
        maze = prepare_maze(maze_matrix)
        result = maze.copy()
        rows, cols = result.shape

        candidates = []
        for row in range(rows):
            for col in range(cols):
                if result[row, col] != WALL_VALUE:
                    continue
                horizontal = (
                    0 < col < cols - 1
                    and result[row, col - 1] == PATH_VALUE
                    and result[row, col + 1] == PATH_VALUE
                )
                vertical = (
                    0 < row < rows - 1
                    and result[row - 1, col] == PATH_VALUE
                    and result[row + 1, col] == PATH_VALUE
                )
                if horizontal or vertical:
                    candidates.append((row, col))

        rng = random.Random(seed)
        count = min(int(wall_count), len(candidates))
        for row, col in rng.sample(candidates, count):
            result[row, col] = PATH_VALUE
        return result
