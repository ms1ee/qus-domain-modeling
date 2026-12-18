"""Maze generation facade: generation and wall removal."""

import numpy as np

from algorithms.common import normalize_algorithm
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import GENERATION_ALGORITHMS, OPEN_VALUE, WALL_VALUE
from maze_validator import MazeValidator


class MazeGenerator:
    """Generates mazes and post-processes them by removing walls."""

    GENERATORS = {
        "dfs": generate_dfs_maze,
        "prim": generate_prim_maze,
    }

    def __init__(self):
        self.validator = MazeValidator()
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: ``"dfs"`` or ``"prim"``.
            size: int or ``(rows, cols)``.
            start_point: ``[row, col]`` start, default ``[0, 0]``.
            seed: optional random seed for reproducibility.

        Returns:
            dict with ``success``, ``algorithm``, ``maze_matrix`` (uint8 0/1
            ndarray or None), ``start_point``, ``end_point``,
            ``generation_time`` and ``error`` (None or message).
        """
        result = {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": None,
        }
        try:
            key = normalize_algorithm(algorithm, GENERATION_ALGORITHMS)
            result["algorithm"] = key
            rng = np.random.default_rng(seed)
            generated = self.GENERATORS[key](size, start_point, rng)
            result.update(generated)
            result["success"] = True
        except Exception as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls and verify connectivity.

        Args:
            maze_matrix: original maze matrix (values 0/1).
            wall_count: number of walls to open (non-negative int).
            seed: optional random seed.

        Returns:
            New uint8 maze matrix with the walls removed. The number of
            removed walls is stored in ``self.last_removed_count``.

        Raises:
            ValueError: for invalid matrices or wall counts.
            RuntimeError: if the post-removal verification fails.
        """
        arr, errors = self.validator.check_inputs(maze_matrix)
        if errors:
            raise ValueError("cannot remove walls: " + "; ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be a non-negative integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        maze = np.array(arr, dtype=np.uint8)
        walls_before = int(np.count_nonzero(maze == WALL_VALUE))
        regions_before = MazeValidator.label_regions(maze)[1]

        # Only interior walls are candidates so the outer border stays closed.
        candidates = np.argwhere(maze[1:-1, 1:-1] == WALL_VALUE) + 1
        rng = np.random.default_rng(seed)
        order = rng.permutation(len(candidates))
        chosen = candidates[order[: int(wall_count)]]
        for r, c in chosen:
            maze[r, c] = OPEN_VALUE
        self.last_removed_count = int(len(chosen))

        remaining = int(np.count_nonzero(maze == WALL_VALUE))
        if remaining != walls_before - self.last_removed_count:
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        regions_after = MazeValidator.label_regions(maze)[1]
        if regions_after > regions_before:
            raise RuntimeError("wall removal broke maze connectivity")
        return maze
