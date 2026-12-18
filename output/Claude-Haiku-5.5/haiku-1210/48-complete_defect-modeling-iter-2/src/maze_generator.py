"""Maze generation facade and wall-removal post-processing."""

import random

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_validator import MazeValidator, count_open_components


class MazeGenerator:
    """Entry point for generating and post-processing mazes.

    Coordinates are [row, column]. Maze matrices use 0 for open cells and
    1 for walls.
    """

    GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self):
        self.last_removed_count = 0
        self.last_warning = None

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: [row, col] starting coordinate, default [0, 0].
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys success, error, maze_matrix, generation_time,
            start_point, end_point, algorithm.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self.GENERATORS:
            return self._generation_failure(
                algorithm,
                "Unsupported generation algorithm "
                f"{algorithm!r}; choose from {sorted(self.GENERATORS)}.",
            )
        try:
            generator = self.GENERATORS[key](size, start_point, seed)
            result = generator.generate()
        except (TypeError, ValueError) as exc:
            return self._generation_failure(key, str(exc))
        result.update({"success": True, "error": None, "algorithm": key})
        return result

    @staticmethod
    def _generation_failure(algorithm, message):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "generation_time": 0.0,
            "start_point": None,
            "end_point": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls while keeping the maze connected.

        Only walls adjacent to at least one open cell are candidates, and a
        removal is kept only if the number of open regions does not grow.

        Args:
            maze_matrix: original maze (numpy.ndarray of 0/1).
            wall_count: number of walls to try to remove (non-negative int).
            seed: optional random seed.

        Returns:
            New numpy.ndarray (uint8) with walls removed. The number of walls
            actually removed is stored in ``last_removed_count``.

        Raises:
            ValueError / TypeError with a descriptive message on bad input.
        """
        errors = MazeValidator.check_format(maze_matrix)
        if errors:
            raise ValueError(" ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count cannot be negative, got {wall_count}")

        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        rows, cols = maze.shape
        walls_before = int(np.count_nonzero(maze))
        rng = random.Random(seed)

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if maze[row, col] == 1 and self._has_open_neighbor(maze, row, col):
                    candidates.append((row, col))
        rng.shuffle(candidates)

        baseline = count_open_components(maze)
        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            maze[row, col] = 0
            if count_open_components(maze) > baseline:
                maze[row, col] = 1
                continue
            removed += 1

        walls_after = int(np.count_nonzero(maze))
        if walls_before - walls_after != removed:
            raise RuntimeError("Wall removal verification failed.")

        self.last_removed_count = removed
        self.last_warning = None
        if removed < wall_count:
            self.last_warning = (
                f"Only {removed} of {wall_count} requested walls could be removed "
                "without disconnecting the maze."
            )
        return maze

    @staticmethod
    def _has_open_neighbor(maze, row, col):
        for d_row, d_col in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            if maze[row + d_row, col + d_col] == 0:
                return True
        return False
