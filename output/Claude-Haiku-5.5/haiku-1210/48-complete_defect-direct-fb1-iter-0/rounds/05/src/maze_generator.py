"""Unified maze generation interface with wall-removal post-processing."""

import random

import numpy as np

from algorithms import dfs_generator, prim_generator
from config import PASSAGE, SUPPORTED_GENERATORS, WALL
from maze_utils import count_components, ensure_maze_array

GENERATORS = {
    "dfs": dfs_generator.generate,
    "prim": prim_generator.generate,
}


class MazeGenerator:
    """Generate mazes with DFS or PRIM and post-process them by removing walls."""

    def __init__(self, seed=None):
        """Create a generator.

        Args:
            seed: Optional seed for reproducible mazes.
        """
        self._rng = random.Random(seed)
        self.last_removal_report = {}

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: Maze size as an int or (rows, cols).
            start_point: Starting [row, col]; defaults to [0, 0].

        Returns:
            dict: keys success, error, algorithm, maze_matrix (uint8 ndarray of 0/1),
            start_point, end_point, generation_time.
        """
        if not isinstance(algorithm, str) or algorithm.lower() not in GENERATORS:
            return self._failure(
                f"unsupported generation algorithm {algorithm!r}; "
                f"choose from {list(SUPPORTED_GENERATORS)}"
            )
        name = algorithm.lower()
        try:
            result = GENERATORS[name](size, start_point, self._rng)
        except (ValueError, TypeError) as exc:
            return self._failure(str(exc))
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove walls while preserving connectivity.

        Outer border walls are preferred to remain; interior walls are removed first.
        The result is verified: the number of walls must drop by the removed count and
        the number of connected regions must not increase. If verification fails the
        original maze is returned unchanged.

        Args:
            maze_matrix: Original maze matrix.
            wall_count: Number of walls to attempt to remove (non-negative int).

        Returns:
            numpy.ndarray: Optimized maze matrix (uint8).

        Raises:
            ValueError: If the maze or wall_count is invalid.
        """
        maze = ensure_maze_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        original = np.array(maze, dtype=np.uint8, copy=True)
        rows, cols = original.shape
        wall_positions = [(int(r), int(c)) for r, c in np.argwhere(original == WALL)]
        interior = [(r, c) for r, c in wall_positions if 0 < r < rows - 1 and 0 < c < cols - 1]
        candidates = interior if interior else wall_positions

        k = min(int(wall_count), len(candidates))
        chosen = self._rng.sample(candidates, k) if k > 0 else []

        result = original.copy()
        for r, c in chosen:
            result[r, c] = PASSAGE

        walls_before = int(np.count_nonzero(original == WALL))
        walls_after = int(np.count_nonzero(result == WALL))
        removed = walls_before - walls_after
        components_before = count_components(original)
        components_after = count_components(result)
        connectivity_preserved = components_after <= components_before
        wall_count_verified = removed == k

        if not (connectivity_preserved and wall_count_verified):
            result = original.copy()
            removed = 0

        self.last_removal_report = {
            "requested": int(wall_count),
            "removed": int(removed),
            "walls_before": walls_before,
            "walls_after": int(np.count_nonzero(result == WALL)),
            "connectivity_preserved": bool(connectivity_preserved),
            "verified": bool(connectivity_preserved and wall_count_verified),
        }
        return result
