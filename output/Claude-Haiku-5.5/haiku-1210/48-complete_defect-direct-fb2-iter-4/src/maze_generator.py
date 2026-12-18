"""Maze generation facade: DFS/PRIM generation and post-generation wall removal."""

import random

import numpy as np

from algorithms.common import coerce_maze, is_connected, neighbors4
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import PASSAGE, WALL

GENERATORS = {
    "dfs": generate_dfs_maze,
    "prim": generate_prim_maze,
}


class MazeGenerator:
    """Generates mazes and optionally removes walls while keeping connectivity."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or (rows, cols).
            start_point: [row, col] starting coordinate, default [0, 0].
            seed: optional integer seed for reproducible output.

        Returns:
            dict with keys maze_matrix, start_point, end_point,
            generation_time, algorithm, success (bool) and error (str or None).
            On invalid input, success is False, maze_matrix is None and error
            contains a description of the problem.
        """
        try:
            if not isinstance(algorithm, str):
                raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
            name = algorithm.strip().lower()
            if name not in GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm '{algorithm}'; "
                    f"choose from {sorted(GENERATORS)}"
                )
            rng = random.Random(seed) if seed is not None else self._rng
            result = GENERATORS[name](size, start_point, rng)
            result.update({"algorithm": name, "success": True, "error": None})
            return result
        except (TypeError, ValueError) as exc:
            return {
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "algorithm": str(algorithm),
                "success": False,
                "error": str(exc),
            }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove up to ``wall_count`` interior walls.

        Each candidate wall is opened only if it touches at least one passage,
        and after the removal the whole passage network is re-checked for
        connectivity; removals that break connectivity are reverted.

        Returns:
            numpy.ndarray (uint8, values 0/1): the optimized maze. The number of
            removed walls is stored in ``self.last_removed_count``.

        Raises:
            TypeError / ValueError for invalid input (messages describe the problem).
            RuntimeError if the post-removal verification fails.
        """
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        wall_count = int(wall_count)
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        maze = coerce_maze(maze_matrix)
        if not is_connected(maze):
            raise ValueError("maze must be fully connected before removing walls")

        matrix = maze.copy()
        rows, cols = matrix.shape
        walls_before = int(np.count_nonzero(matrix == WALL))

        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if matrix[r, c] == WALL
        ]
        self._rng.shuffle(candidates)

        removed = 0
        for point in candidates:
            if removed >= wall_count:
                break
            if not any(matrix[q] == PASSAGE for q in neighbors4(point, matrix.shape)):
                continue
            matrix[point] = PASSAGE
            if is_connected(matrix):
                removed += 1
            else:
                matrix[point] = WALL

        walls_after = int(np.count_nonzero(matrix == WALL))
        if walls_before - walls_after != removed:
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if not is_connected(matrix):
            raise RuntimeError("wall removal verification failed: maze became disconnected")

        self.last_removed_count = removed
        return matrix
