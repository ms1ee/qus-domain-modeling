"""High-level maze generation and post-processing interface."""

import random

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    PATH_VALUE,
    WALL_VALUE,
    check_maze_array,
    is_connected,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import DEFAULT_START_POINT, SUPPORTED_GENERATORS


def _error_result(algorithm, message):
    """Build a generation failure result with all standard keys."""
    return {
        "success": False,
        "error": message,
        "algorithm": algorithm,
        "size": None,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
    }


class MazeGenerator:
    """Facade for maze generation (DFS, PRIM) and wall removal."""

    ALGORITHMS = {"dfs": generate_dfs_maze, "prim": generate_prim_maze}

    def __init__(self, seed=None):
        self.seed = seed
        self.last_walls_removed = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        algorithm   -- "dfs" or "prim"
        size        -- int or (rows, cols)
        start_point -- [row, col] in maze coordinates, default [0, 0]

        Returns a dict with keys: success, error, algorithm, size, maze_matrix
        (uint8 array of 0/1), start_point, end_point, generation_time.
        Invalid inputs produce success=False with a descriptive error.
        """
        if start_point is None:
            start_point = list(DEFAULT_START_POINT)
        if not isinstance(algorithm, str):
            return _error_result(str(algorithm), "algorithm must be a string")
        name = algorithm.strip().lower()
        if name not in self.ALGORITHMS:
            return _error_result(
                name,
                f"unsupported generation algorithm '{algorithm}'; choose from "
                f"{', '.join(SUPPORTED_GENERATORS)}",
            )
        if seed is None:
            seed = self.seed
        try:
            return self.ALGORITHMS[name](size, start_point=start_point, seed=seed)
        except Exception as exc:  # the public interface must never crash
            return _error_result(name, f"{type(exc).__name__}: {exc}")

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove wall cells to create loops in the maze.

        Only interior walls with at least two open orthogonal neighbours are
        removable, so the border and isolated pillars stay intact. Removing a
        wall never disconnects open cells, and connectivity is verified after
        removal. Returns a new uint8 matrix; the number of removed walls is
        stored in self.last_walls_removed.

        Raises ValueError for invalid inputs.
        """
        maze = check_maze_array(maze_matrix)
        if (isinstance(wall_count, bool)
                or not isinstance(wall_count, (int, np.integer))
                or int(wall_count) < 0):
            raise ValueError(f"wall_count must be a non-negative integer, got {wall_count!r}")
        wall_count = int(wall_count)

        rng = random.Random(seed if seed is not None else self.seed)
        result = maze.copy()
        rows, cols = result.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] == WALL_VALUE:
                    open_neighbors = sum(
                        1 for dr, dc in DIRECTIONS if result[r + dr, c + dc] == PATH_VALUE
                    )
                    if open_neighbors >= 2:
                        candidates.append((r, c))
        rng.shuffle(candidates)
        to_remove = candidates[:wall_count]
        for r, c in to_remove:
            result[r, c] = PATH_VALUE

        removed = len(to_remove)
        walls_before = int((maze == WALL_VALUE).sum())
        walls_after = int((result == WALL_VALUE).sum())
        if walls_before - walls_after != removed:
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if is_connected(maze) and not is_connected(result):
            raise RuntimeError("wall removal verification failed: maze became disconnected")

        self.last_walls_removed = removed
        return result
