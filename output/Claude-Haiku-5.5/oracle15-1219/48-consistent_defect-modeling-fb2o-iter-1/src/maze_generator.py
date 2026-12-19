"""Maze generation facade and wall-removal post-processing."""

import numbers
import random

import numpy as np

from algorithms.common import parse_maze
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import DEFAULT_CONFIG


def _count_components(maze):
    """Count 4-connected components of path cells (value 0)."""
    open_mask = maze == 0
    seen = np.zeros(maze.shape, dtype=bool)
    rows, cols = maze.shape
    count = 0
    for row in range(rows):
        for col in range(cols):
            if open_mask[row, col] and not seen[row, col]:
                count += 1
                seen[row, col] = True
                stack = [(row, col)]
                while stack:
                    c_row, c_col = stack.pop()
                    for n_row, n_col in (
                        (c_row - 1, c_col),
                        (c_row + 1, c_col),
                        (c_row, c_col - 1),
                        (c_row, c_col + 1),
                    ):
                        if (
                            0 <= n_row < rows
                            and 0 <= n_col < cols
                            and open_mask[n_row, n_col]
                            and not seen[n_row, n_col]
                        ):
                            seen[n_row, n_col] = True
                            stack.append((n_row, n_col))
    return count


class WallRemover:
    """Randomly removes walls that separate two adjacent path cells."""

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove up to wall_count removable walls.

        Args:
            maze_matrix: original maze matrix (0 path, 1 wall).
            wall_count: number of walls to remove.
            seed: optional random seed.

        Returns:
            New maze matrix with the selected walls opened (1 becomes 0).

        Raises:
            ValueError: for invalid wall_count or matrix.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, numbers.Integral):
            raise ValueError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        maze = parse_maze(maze_matrix).copy()
        rows, cols = maze.shape

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if maze[row, col] == 0:
                    continue
                vertical = maze[row - 1, col] == 0 and maze[row + 1, col] == 0
                horizontal = maze[row, col - 1] == 0 and maze[row, col + 1] == 0
                if vertical or horizontal:
                    candidates.append((row, col))

        before = _count_components(maze)
        rng = random.Random(seed)
        count = min(int(wall_count), len(candidates))
        for row, col in rng.sample(candidates, count):
            maze[row, col] = 0
        after = _count_components(maze)
        if after > before:
            raise RuntimeError("Wall removal unexpectedly disconnected the maze")
        return maze


class MazeGenerator:
    """Entry point for generating and post-processing mazes."""

    ALGORITHMS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, config=None):
        self.config = config or DEFAULT_CONFIG
        self.wall_remover = WallRemover()

    def generate(self, algorithm, size=None, start_point=None, seed=None):
        """Generate a maze with "dfs" or "prim".

        Args:
            algorithm: generation algorithm name.
            size: cells per side; defaults to config value.
            start_point: starting cell [row, col]; defaults per algorithm.
            seed: optional random seed.

        Returns:
            dict with maze_matrix, start_point, end_point, generation_time,
            algorithm and success. On failure success is False and error is set.
        """
        key = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if key not in self.ALGORITHMS:
            return self._error(f"Unknown generation algorithm {algorithm!r}; use 'dfs' or 'prim'")
        if size is None:
            size = self.config.default_generation_size
        if start_point is None:
            start_point = (
                self.config.default_start_dfs if key == "dfs" else self.config.default_start_prim
            )
        generator = self.ALGORITHMS[key]()
        try:
            result = generator.generate(size, start_point, seed)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))
        result["algorithm"] = key
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Remove a number of walls between adjacent path cells.

        Returns:
            numpy.ndarray with the optimized maze matrix.
        """
        return self.wall_remover.remove_walls(maze_matrix, wall_count)

    @staticmethod
    def _error(message):
        return {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "success": False,
            "error": message,
        }
