"""Maze generation facade and wall-removal post-processing."""
import random

import numpy as np

from algorithms.common import check_maze_matrix, count_open_components, count_open_neighbors
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import DEFAULT_START_POINT, GENERATION_ALGORITHMS

_GENERATORS = {"dfs": generate_dfs_maze, "prim": generate_prim_maze}


class MazeGenerator:
    """Generate mazes with DFS or Prim and post-process them by removing walls."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); even values are increased by 1.
            start_point: optional [row, col]; defaults to [0, 0] (snapped to a passage cell).

        Returns:
            dict with success, error, maze_matrix (uint8 ndarray or None),
            start_point, end_point, generation_time and algorithm.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else str(algorithm)
        if start_point is None:
            start_point = list(DEFAULT_START_POINT)
        generator = _GENERATORS.get(name)
        if generator is None:
            return self._failure(name, f"unsupported generation algorithm '{algorithm}'; "
                                 f"supported: {', '.join(GENERATION_ALGORITHMS)}")
        try:
            seed = self._rng.randrange(2 ** 31)
            result = generator(size, start_point, seed=seed)
        except (TypeError, ValueError) as exc:
            return self._failure(name, str(exc))
        except Exception as exc:  # defensive
            return self._failure(name, f"unexpected generation error: {exc}")
        result["maze_matrix"] = result["maze_matrix"].astype(np.uint8)
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly open up to wall_count interior walls while keeping connectivity.

        Only interior walls with at least two open neighbours are candidates, so
        the border is preserved and the number of open regions never increases.
        The actual number removed is stored in last_removed_count.

        Returns:
            New uint8 maze matrix with the selected walls turned into paths.

        Raises:
            ValueError for invalid matrices or negative/non-integer wall counts.
        """
        try:
            check_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            raise ValueError(str(exc)) from exc
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must not be negative")

        maze = maze_matrix.astype(np.uint8, copy=True)
        rows, cols = maze.shape
        base_components = count_open_components(maze)

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if maze[row, col] == 1 and count_open_neighbors(maze, row, col) >= 2:
                    candidates.append((row, col))
        self._rng.shuffle(candidates)

        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            if maze[row, col] == 0 or count_open_neighbors(maze, row, col) < 2:
                continue
            maze[row, col] = 0
            if count_open_components(maze) != base_components:
                maze[row, col] = 1
                continue
            removed += 1
        self.last_removed_count = removed
        return maze

    @staticmethod
    def _failure(name, message):
        return {
            "success": False,
            "error": message,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": name,
        }
