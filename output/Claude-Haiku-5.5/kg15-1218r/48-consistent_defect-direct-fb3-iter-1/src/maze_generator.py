"""Maze generation facade and wall-removal post-processing."""

import random

import numpy as np

from algorithms.common import as_maze_array, count_components
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import (
    DEFAULT_DFS_START,
    DEFAULT_PRIM_START,
    PATH_VALUE,
    SUPPORTED_GENERATORS,
    WALL_VALUE,
)


class MazeGenerator:
    """High-level interface for generating and post-processing mazes."""

    _GENERATORS = {
        "dfs": (generate_dfs_maze, DEFAULT_DFS_START),
        "prim": (generate_prim_maze, DEFAULT_PRIM_START),
    }

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: optional [row, col]; defaults to [0, 0] for DFS and
                [1, 1] for PRIM.
            seed: optional random seed.

        Returns:
            dict with keys success, maze_matrix, start_point, end_point,
            generation_time, algorithm, size, and error (None on success).
            On invalid input success is False and error describes the problem.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in SUPPORTED_GENERATORS:
            return self._error(algorithm, f"unsupported algorithm {algorithm!r}; "
                                          f"choose from {list(SUPPORTED_GENERATORS)}")
        func, default_start = self._GENERATORS[name]
        point = default_start if start_point is None else start_point
        try:
            result = func(size, point, seed)
        except (TypeError, ValueError) as exc:
            return self._error(name, str(exc))
        except Exception as exc:  # pragma: no cover - safety net
            return self._error(name, f"unexpected generation error: {exc}")
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly open a number of interior walls between two path cells.

        A wall is a candidate if it is a 1 whose two opposite neighbours are
        both 0 (horizontally or vertically). Opening walls never disconnects
        the maze; connectivity is verified after the removal.

        Args:
            maze_matrix: original maze (0 = path, 1 = wall).
            wall_count: number of walls to remove (non-negative int). If fewer
                candidates exist, all candidates are removed.
            seed: optional random seed.

        Returns:
            numpy.ndarray (uint8) with the optimized maze.

        Raises:
            TypeError / ValueError for invalid arguments or maze.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")
        maze = as_maze_array(maze_matrix).copy()
        rows, cols = maze.shape

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if maze[row, col] != WALL_VALUE:
                    continue
                horizontal = maze[row, col - 1] == PATH_VALUE and maze[row, col + 1] == PATH_VALUE
                vertical = maze[row - 1, col] == PATH_VALUE and maze[row + 1, col] == PATH_VALUE
                if horizontal or vertical:
                    candidates.append((row, col))

        rng = random.Random(seed)
        rng.shuffle(candidates)
        components_before = count_components(maze)
        original = maze.copy()

        for row, col in candidates[: int(wall_count)]:
            maze[row, col] = PATH_VALUE

        if count_components(maze) > components_before:
            # Should never happen since only walls between open cells are removed.
            raise RuntimeError("wall removal broke maze connectivity")
        if not np.array_equal(original, maze) and maze.dtype != np.uint8:
            maze = maze.astype(np.uint8)
        return maze

    @staticmethod
    def _error(algorithm, message):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
