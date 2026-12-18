"""Maze generation facade and post-processing (wall removal)."""

from __future__ import annotations

import numbers
from typing import Optional, Tuple

import numpy as np

from algorithms.common import count_reachable, to_maze_array
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import (
    DEFAULT_START_POINT,
    OPEN_VALUE,
    SUPPORTED_GENERATORS,
    WALL_VALUE,
    normalize_algorithm_name,
)


def _normalize_size(size):
    """Accept an integer as a square maze size; other values are returned unchanged."""
    if isinstance(size, numbers.Integral) and not isinstance(size, bool):
        return (int(size), int(size))
    return size


class WallRemover:
    """Randomly remove interior walls and verify the result.

    Boundary walls are never removed, so the maze keeps its outer frame.
    """

    def __init__(self, rng: Optional[np.random.Generator] = None):
        self.rng = rng if rng is not None else np.random.default_rng()

    def remove(self, maze_matrix, wall_count) -> Tuple[np.ndarray, int]:
        """Remove up to wall_count interior walls.

        Returns:
            (optimized maze matrix, number of walls actually removed)

        Raises:
            TypeError / ValueError for invalid input, RuntimeError if
            verification of the result fails.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, numbers.Integral):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {int(wall_count)}")
        maze = to_maze_array(maze_matrix)
        open_cells = np.argwhere(maze == OPEN_VALUE)
        if len(open_cells) == 0:
            raise ValueError("maze has no open cells")
        start = (int(open_cells[0][0]), int(open_cells[0][1]))

        walls_before = int(np.count_nonzero(maze == WALL_VALUE))
        reachable_before = count_reachable(maze, start)

        candidates = np.argwhere(maze[1:-1, 1:-1] == WALL_VALUE) + 1
        k = min(int(wall_count), len(candidates))
        result = maze.copy()
        if k > 0:
            chosen = self.rng.choice(len(candidates), size=k, replace=False)
            for idx in chosen:
                r, c = candidates[idx]
                result[r, c] = OPEN_VALUE

        removed = walls_before - int(np.count_nonzero(result == WALL_VALUE))
        if removed != k:
            raise RuntimeError(
                f"wall removal verification failed: expected {k} removed, got {removed}"
            )

        reachable_after = count_reachable(result, start)
        if reachable_after < reachable_before:
            raise RuntimeError("maze connectivity decreased after wall removal")
        return result, removed


class MazeGenerator:
    """Facade for generating mazes with DFS or Prim's algorithm.

    Example:
        gen = MazeGenerator(seed=1)
        out = gen.generate("dfs", (21, 31))
    """

    def __init__(self, seed: Optional[int] = None):
        self.rng = np.random.default_rng(seed)
        self.algorithm_name: Optional[str] = None
        self.size: Optional[Tuple[int, int]] = None
        self.start_point: Optional[list] = None
        self._generators = {
            "dfs": DFSGenerator(self.rng),
            "prim": PrimGenerator(self.rng),
        }

    def generate(self, algorithm, size, start_point=None) -> dict:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim" (case-insensitive).
            size: (rows, cols) maze dimensions, or a single integer for a square maze.
            start_point: [row, col] starting point, defaults to [0, 0].

        Returns:
            dict with keys success, error, algorithm, maze_matrix (uint8 ndarray),
            start_point, end_point, generation_time. On failure maze_matrix,
            start_point and end_point are None and error describes the problem.
        """
        key = normalize_algorithm_name(algorithm)
        if key not in SUPPORTED_GENERATORS:
            return self._error(
                f"unsupported algorithm {algorithm!r}; choose from {list(SUPPORTED_GENERATORS)}",
                key,
            )
        if start_point is None:
            start_point = list(DEFAULT_START_POINT)
        try:
            result = self._generators[key].generate(_normalize_size(size), start_point)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc), key)

        self.algorithm_name = key
        self.size = (int(result.maze_matrix.shape[0]), int(result.maze_matrix.shape[1]))
        self.start_point = list(result.start_point)
        return {
            "success": True,
            "error": None,
            "algorithm": key,
            "maze_matrix": result.maze_matrix,
            "start_point": list(result.start_point),
            "end_point": list(result.end_point),
            "generation_time": result.generation_time,
        }

    def remove_walls(self, maze_matrix, wall_count) -> np.ndarray:
        """Post-process a maze by removing wall_count random interior walls.

        Returns:
            optimized maze matrix (uint8). If no interior walls are available,
            an unchanged copy is returned. The removal is verified and the
            connectivity of open cells is checked.

        Raises:
            TypeError / ValueError / RuntimeError with a descriptive message.
        """
        optimized, _ = WallRemover(self.rng).remove(maze_matrix, wall_count)
        return optimized

    @staticmethod
    def _error(message: str, algorithm) -> dict:
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
