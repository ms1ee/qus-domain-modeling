"""High-level maze generation facade (DFS / Prim) and wall removal."""

import random

import numpy as np

from algorithms.base import count_open_components, ensure_maze_array
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator


class MazeGenerator:
    """Generate mazes and post-process them by removing walls."""

    GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, seed=None):
        """Create a generator.

        Args:
            seed: optional seed making generation and wall removal reproducible.
        """
        self._rng = random.Random(seed)

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze with the chosen algorithm.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) maze dimensions.
            start_point: [row, col] starting coordinate (default [0, 0]).

        Returns:
            dict with success (bool), error (None or message), maze_matrix
            (uint8 ndarray, 0 = path, 1 = wall), start_point, end_point,
            generation_time (seconds), size and algorithm. On failure
            maze_matrix is None and error describes the problem.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self.GENERATORS:
            return self._error(
                f"unsupported algorithm {algorithm!r}; choose from 'dfs' or 'prim'"
            )
        generator = self.GENERATORS[key]()
        try:
            result = generator.generate(size, start_point, self._rng)
        except ValueError as exc:
            return self._error(str(exc))
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly turn wall cells into paths.

        Only interior walls are candidates, so the outer boundary stays
        intact. A wall is removed only if it touches at least one open cell,
        which keeps the open region connected. The number of removed walls
        equals wall_count unless fewer candidate walls exist.

        Args:
            maze_matrix: 0/1 numpy array (0 = path, 1 = wall).
            wall_count: non-negative number of walls to remove.

        Returns:
            New uint8 maze matrix with the walls removed.

        Raises:
            ValueError: for invalid matrices or wall counts.
        """
        maze = ensure_maze_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        result = maze.astype(np.uint8, copy=True)
        rows, cols = result.shape
        components_before = count_open_components(result == 0)

        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if result[r, c] == 1
        ]
        self._rng.shuffle(candidates)

        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            if self._touches_open_cell(result, row, col):
                result[row, col] = 0
                removed += 1

        components_after = count_open_components(result == 0)
        if components_after > components_before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")
        return result

    @staticmethod
    def _touches_open_cell(maze, row, col):
        """Return True if any 4-neighbour of (row, col) is a path cell."""
        for d_row, d_col in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            n_row = row + d_row
            n_col = col + d_col
            if 0 <= n_row < maze.shape[0] and 0 <= n_col < maze.shape[1] and maze[n_row, n_col] == 0:
                return True
        return False

    @staticmethod
    def _error(message):
        """Build the error result dictionary for generate()."""
        return {
            "success": False,
            "error": message,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
            "algorithm": None,
        }
