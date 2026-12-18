"""High-level maze generation facade and wall-removal post-processing."""

import numpy as np

from algorithms.common import (
    coerce_maze,
    count_open_regions,
    generation_failure,
    open_neighbors,
)
from algorithms.dfs_generator import generate_dfs
from algorithms.prim_generator import generate_prim
from config import OPEN, WALL


def _open_random_walls(grid, wall_count, seed=None):
    """Open up to ``wall_count`` interior walls that separate open cells.

    Only walls with at least two open orthogonal neighbours are candidates,
    so every removal actually changes the maze. Connectivity is verified:
    opening walls can never split existing open regions, and the number of
    regions after removal is checked against the original.
    """
    result = grid.copy()
    rows, cols = result.shape
    initial_regions = count_open_regions(result)

    candidates = []
    for row in range(1, rows - 1):
        for col in range(1, cols - 1):
            if result[row, col] == WALL and len(open_neighbors(result, (row, col))) >= 2:
                candidates.append((row, col))

    rng = np.random.default_rng(seed)
    order = rng.permutation(len(candidates)) if candidates else []
    removed = 0
    for idx in order:
        if removed >= wall_count:
            break
        row, col = candidates[int(idx)]
        if result[row, col] == WALL and len(open_neighbors(result, (row, col))) >= 2:
            result[row, col] = OPEN
            removed += 1

    if count_open_regions(result) > initial_regions:
        raise RuntimeError("wall removal broke maze connectivity")
    return result


class MazeGenerator:
    """Generate mazes with DFS or Prim and post-process them."""

    ALGORITHMS = {
        "dfs": generate_dfs,
        "prim": generate_prim,
    }

    def __init__(self):
        self.last_error = None
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) maze dimensions.
            start_point: [row, col] starting point, default [0, 0].
            seed: optional random seed.

        Returns:
            dict with keys maze_matrix, start_point, end_point,
            generation_time, error, success and algorithm.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self.ALGORITHMS:
            message = (
                f"unsupported algorithm {algorithm!r}; "
                f"choose from {', '.join(self.ALGORITHMS)}"
            )
            self.last_error = message
            result = generation_failure(message)
            result["algorithm"] = str(algorithm)
            result["success"] = False
            return result

        try:
            result = self.ALGORITHMS[key](size, start_point, seed)
        except Exception as exc:  # defensive: never crash the caller
            result = generation_failure(f"unexpected error in {key}: {exc}")
        result["algorithm"] = key
        result["success"] = result.get("error") is None
        self.last_error = result.get("error")
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls while keeping the maze connected.

        Args:
            maze_matrix: original maze (2D array of 0/1).
            wall_count: number of walls to attempt to remove (non-negative int).
            seed: optional random seed.

        Returns:
            numpy.ndarray (uint8) with walls removed. ``last_removed_count``
            holds the number of walls actually removed and ``last_error``
            describes any problem. On invalid matrix input an empty (0, 0)
            array is returned.
        """
        self.last_removed_count = 0
        try:
            grid = coerce_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            self.last_error = f"invalid maze matrix: {exc}"
            return np.zeros((0, 0), dtype=np.uint8)

        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            self.last_error = "wall_count must be an integer"
            return grid
        if wall_count < 0:
            self.last_error = f"wall_count must be non-negative, got {wall_count}"
            return grid

        walls_before = int(np.count_nonzero(grid == WALL))
        try:
            optimized = _open_random_walls(grid, int(wall_count), seed)
        except Exception as exc:
            self.last_error = f"wall removal failed: {exc}"
            return grid

        walls_after = int(np.count_nonzero(optimized == WALL))
        self.last_removed_count = walls_before - walls_after
        if self.last_removed_count < wall_count:
            self.last_error = (
                f"only {self.last_removed_count} of {wall_count} requested walls "
                "could be removed without breaking the maze"
            )
        else:
            self.last_error = None
        return optimized
