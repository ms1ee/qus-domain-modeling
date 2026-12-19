"""Maze generation facade: generation with DFS/Prim and wall removal."""

import random
from collections import deque

import numpy as np

from algorithms.common import (
    coerce_maze,
    is_int_value,
    open_neighbors,
    reachable_cells,
    DIRECTIONS,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator


class MazeGenerator:
    """Entry point for maze generation and post-processing."""

    def __init__(self):
        self._generators = {
            "dfs": DFSGenerator(),
            "prim": PrimGenerator(),
        }
        self.last_removed_count = 0

    @staticmethod
    def _error_result(algorithm, message):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze with the chosen algorithm.

        Args:
            algorithm: "dfs" or "prim" (case-insensitive).
            size: int or (rows, cols); must be at least 3 in each dimension.
            start_point: [row, col] start (default [0, 0]).
            seed: optional random seed.

        Returns:
            dict with keys success, error, algorithm, maze_matrix (uint8 0/1
            ndarray), start_point, end_point and generation_time.
            Invalid input yields success=False with a descriptive error.
        """
        key = str(algorithm).strip().lower()
        generator = self._generators.get(key)
        if generator is None:
            return self._error_result(
                key, f"unsupported generation algorithm '{algorithm}'; choose from dfs, prim"
            )
        try:
            result = generator.generate(size, start_point=start_point, seed=seed)
        except (TypeError, ValueError) as exc:
            return self._error_result(key, str(exc))
        result["success"] = True
        result["error"] = None
        result["algorithm"] = key
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls while keeping the maze connected.

        A wall is only removed if it touches the main open region, so no
        isolated pocket is created; every removal is verified before it is
        kept. Border walls are never removed. If fewer than wall_count walls
        can be removed, as many as possible are removed.

        Args:
            maze_matrix: 2-D 0/1 maze matrix.
            wall_count: number of walls to try to remove (non-negative int).
            seed: optional random seed.

        Returns:
            numpy.ndarray (uint8, 0/1) with the optimized maze. The number of
            walls actually removed is stored in self.last_removed_count.

        Raises:
            TypeError / ValueError with a descriptive message on invalid input.
        """
        if not is_int_value(wall_count):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")
        arr, errors = coerce_maze(maze_matrix)
        if errors:
            raise ValueError("invalid maze_matrix: " + "; ".join(errors))

        grid = arr == 0
        rows, cols = grid.shape
        open_cells = np.argwhere(grid)
        if open_cells.size == 0:
            raise ValueError("maze_matrix contains no open cells")

        anchor = (int(open_cells[0][0]), int(open_cells[0][1]))
        reach = reachable_cells(grid, anchor)
        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if not grid[r, c]
        ]
        random.Random(seed).shuffle(candidates)

        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            # Verify connectivity: the new opening must join the main region.
            if not any((r + dr, c + dc) in reach for dr, dc in DIRECTIONS):
                continue
            grid[r, c] = True
            reach.add((r, c))
            queue = deque([(r, c)])
            while queue:
                current = queue.popleft()
                for nb in open_neighbors(grid, current):
                    if nb not in reach:
                        reach.add(nb)
                        queue.append(nb)
            removed += 1

        result = np.where(grid, 0, 1).astype(np.uint8)
        walls_before = int(np.count_nonzero(arr == 1))
        walls_after = int(np.count_nonzero(result == 1))
        if walls_before - walls_after != removed:
            raise RuntimeError("wall removal verification failed")
        self.last_removed_count = removed
        return result
