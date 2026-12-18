"""Maze generation facade and wall removal post-processing."""

import random

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from common import count_open_components, validate_maze_array, validate_size


class MazeGenerator:
    """Entry point for generating mazes and post-processing them."""

    ALGORITHMS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self):
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Returns a dict with keys: maze_matrix, start_point, end_point,
        generation_time, algorithm, success, error.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        try:
            if name not in self.ALGORITHMS:
                raise ValueError(f"unsupported algorithm {algorithm!r}; choose 'dfs' or 'prim'")
            size = validate_size(size)
            generator = self.ALGORITHMS[name](size, start_point, seed)
            result = generator.generate()
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "algorithm": name,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
            }
        result["algorithm"] = name
        result["success"] = True
        result["error"] = None
        return result

    @staticmethod
    def _bridges(maze, row, col):
        """True if the wall at (row, col) connects two open cells on an axis."""
        vertical = maze[row - 1, col] == 0 and maze[row + 1, col] == 0
        horizontal = maze[row, col - 1] == 0 and maze[row, col + 1] == 0
        return bool(vertical or horizontal)

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly open wall_count interior walls and return the new maze matrix.

        Walls that join two open cells are preferred so that loops are created.
        The outer border is never removed. Raises TypeError/ValueError for bad input.
        """
        validate_maze_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        maze = np.array(maze_matrix, dtype=np.uint8)
        rows, cols = maze.shape
        interior = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if maze[r, c] == 1
        ]
        preferred = [p for p in interior if self._bridges(maze, p[0], p[1])]
        others = [p for p in interior if p not in set(preferred)]

        rng = random.Random(seed)
        rng.shuffle(preferred)
        rng.shuffle(others)
        chosen = (preferred + others)[: int(wall_count)]

        before = count_open_components(maze)
        for r, c in chosen:
            maze[r, c] = 0
        after = count_open_components(maze)
        if after > before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")

        self.last_removed_count = len(chosen)
        return maze
