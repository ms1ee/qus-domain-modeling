"""Maze generation and post-processing (wall removal)."""

import numbers

import numpy as np

from algorithms.common import (
    as_maze_array,
    count_open_components,
    normalize_algorithm,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import DEFAULT_START_POINT, GENERATION_ALGORITHMS, PATH_VALUE, WALL_VALUE


class MazeGenerator:
    """Generate mazes with DFS or PRIM and post-process them by removing walls."""

    def __init__(self):
        self._generators = {
            "dfs": DFSGenerator(),
            "prim": PrimGenerator(),
        }
        self.last_removal_report = None

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim" (case-insensitive).
            size: int or (rows, cols).
            start_point: [row, col] starting position, default [0, 0].
            seed: optional random seed for reproducibility.

        Returns:
            dict with success, error, maze_matrix (uint8 0/1 numpy array),
            start_point, end_point, generation_time, algorithm and size.
        """
        if start_point is None:
            start_point = list(DEFAULT_START_POINT)
        try:
            key = normalize_algorithm(algorithm, GENERATION_ALGORITHMS)
            result = self._generators[key].generate(size, start_point, seed)
        except ValueError as exc:
            return {
                "success": False,
                "error": str(exc),
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "algorithm": algorithm,
                "size": None,
            }
        except Exception as exc:  # defensive: never crash the caller
            return {
                "success": False,
                "error": f"unexpected error during generation: {exc}",
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "algorithm": algorithm,
                "size": None,
            }
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls that connect open cells.

        Only walls that lie between two open cells (vertically or horizontally) are
        candidates, so each removal creates an additional passage. Connectivity is
        verified before and after removal. A report is stored in
        self.last_removal_report.

        Args:
            maze_matrix: original maze matrix.
            wall_count: number of walls to remove.
            seed: optional random seed.

        Returns:
            numpy.ndarray (uint8) with the optimized maze.

        Raises:
            ValueError: for invalid maze or wall_count.
        """
        maze = as_maze_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, numbers.Integral):
            raise ValueError("wall_count must be a non-negative integer")
        wall_count = int(wall_count)
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = maze.shape
        result = maze.copy()
        walls_before = int(np.sum(result == WALL_VALUE))
        components_before = count_open_components(result)

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] != WALL_VALUE:
                    continue
                vertical = result[r - 1, c] == PATH_VALUE and result[r + 1, c] == PATH_VALUE
                horizontal = result[r, c - 1] == PATH_VALUE and result[r, c + 1] == PATH_VALUE
                if vertical or horizontal:
                    candidates.append((r, c))

        rng = np.random.default_rng(seed)
        k = min(wall_count, len(candidates))
        removed_positions = []
        if k > 0:
            order = rng.permutation(len(candidates))[:k]
            for idx in order:
                r, c = candidates[int(idx)]
                result[r, c] = PATH_VALUE
                removed_positions.append([r, c])

        walls_after = int(np.sum(result == WALL_VALUE))
        components_after = count_open_components(result)
        if components_after > components_before:
            raise RuntimeError("connectivity check failed after wall removal")
        if walls_before - walls_after != len(removed_positions):
            raise RuntimeError("wall removal verification failed")

        self.last_removal_report = {
            "requested": wall_count,
            "removed": len(removed_positions),
            "walls_before": walls_before,
            "walls_after": walls_after,
            "connectivity_preserved": True,
            "removed_positions": removed_positions,
        }
        return result
