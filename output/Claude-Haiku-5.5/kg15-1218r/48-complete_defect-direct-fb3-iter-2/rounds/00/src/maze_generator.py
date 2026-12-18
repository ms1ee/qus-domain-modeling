"""High-level maze generation and post-processing interface."""

import numpy as np

from algorithms import dfs_generator, prim_generator
from algorithms.common import (
    count_components,
    is_int,
    to_maze_array,
)
from config import GENERATOR_ALGORITHMS, PASSAGE, WALL, normalize_algorithm_name

_GENERATORS = {
    "dfs": dfs_generator.generate_maze,
    "prim": prim_generator.generate_maze,
}


class MazeGenerator:
    """Generates mazes with DFS or PRIM and removes walls from existing mazes."""

    def generate(self, algorithm, size, start_point=(0, 0), seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or [rows, cols] maze dimensions.
            start_point: [row, col] starting point, default [0, 0].
            seed: optional random seed.

        Returns:
            dict with keys maze_matrix, start_point, end_point, generation_time,
            algorithm, success and error. On failure success is False,
            maze_matrix is None and error describes the problem.
        """
        try:
            name = normalize_algorithm_name(algorithm, GENERATOR_ALGORITHMS)
        except ValueError as exc:
            return self._failure(str(algorithm), str(exc))
        try:
            result = _GENERATORS[name](size, start_point=start_point, seed=seed)
        except (TypeError, ValueError) as exc:
            return self._failure(name, str(exc))
        result["algorithm"] = name
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls from a maze and verify connectivity.

        Args:
            maze_matrix: original maze (ndarray of 0/1).
            wall_count: number of walls to remove (non-negative int).
            seed: optional random seed.

        Returns:
            A new uint8 maze matrix with exactly wall_count walls removed.

        Raises:
            ValueError: for invalid maze or wall_count, or if wall_count exceeds the
                number of interior walls available.
            TypeError: if the maze matrix is not numeric.
        """
        grid = to_maze_array(maze_matrix)
        if not is_int(wall_count):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        candidates = np.argwhere(grid[1:-1, 1:-1] == WALL) + 1
        if wall_count > len(candidates):
            raise ValueError(
                f"cannot remove {wall_count} walls: only {len(candidates)} interior walls exist"
            )

        result = grid.copy()
        if wall_count == 0:
            return result

        connected_before = count_components(grid) == 1
        rng = np.random.default_rng(seed)
        chosen = rng.choice(len(candidates), size=wall_count, replace=False)
        for index in chosen:
            row, col = candidates[index]
            result[row, col] = PASSAGE

        removed = int(np.count_nonzero(grid == WALL)) - int(np.count_nonzero(result == WALL))
        if removed != wall_count:
            raise RuntimeError(
                f"wall removal verification failed: removed {removed} of {wall_count} walls"
            )
        if connected_before and count_components(result) != 1:
            raise RuntimeError("wall removal broke maze connectivity")
        return result

    @staticmethod
    def _failure(algorithm, message):
        return {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": algorithm,
            "success": False,
            "error": message,
        }
