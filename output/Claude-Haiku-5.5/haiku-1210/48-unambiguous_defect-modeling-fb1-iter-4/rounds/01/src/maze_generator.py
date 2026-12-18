"""Maze generation facade plus wall-removal post-processing."""

from __future__ import annotations

import time

import numpy as np

from algorithms.common import (
    PATH,
    WALL,
    bfs_distances,
    farthest_cell,
    to_grid,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config

GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}


class MazeGenerator:
    """Generates mazes with DFS or PRIM and optionally removes walls.

    Maze format: numpy.ndarray, dtype uint8, 0 = path, 1 = wall, shape (n, n)
    with n odd. Coordinates are [row, column].
    """

    def __init__(self, config: Config | None = None) -> None:
        self.config = config or Config()
        self.size: int | None = None
        self.start_point: list | None = None
        self.generation_time: float = 0.0
        self.last_removed_walls: int = 0

    def generate(
        self,
        algorithm: str,
        size: int,
        start_point=None,
        seed: int | None = None,
        wall_count: int = 0,
    ) -> dict:
        """Generate a maze.

        Returns a dict with keys: success, maze_matrix, start_point, end_point,
        generation_time, algorithm, size, error.
        ``start_point`` is snapped to the nearest maze cell; the snapped value is
        returned. ``end_point`` is the cell farthest from the start.
        """
        key = algorithm.lower().strip() if isinstance(algorithm, str) else None
        if key not in GENERATORS:
            return self._error(f"Unsupported generation algorithm '{algorithm}'. "
                               f"Choose from {sorted(GENERATORS)}.")
        if start_point is None:
            start_point = self.config.get("default_start_point", [0, 0])
        try:
            generator = GENERATORS[key]()
            rng = np.random.default_rng(seed)
            started = time.perf_counter()
            matrix = generator.generate(size, start_point, rng)
            if wall_count:
                matrix = self.remove_walls(matrix, wall_count, seed=seed)
            elapsed = time.perf_counter() - started
            start = generator.start_point
            end = farthest_cell(matrix, start)
        except Exception as exc:  # noqa: BLE001 - converted into error result
            return self._error(str(exc))

        self.size = int(matrix.shape[0])
        self.start_point = [int(start[0]), int(start[1])]
        self.generation_time = elapsed
        return {
            "success": True,
            "maze_matrix": matrix,
            "start_point": [int(start[0]), int(start[1])],
            "end_point": [int(end[0]), int(end[1])],
            "generation_time": elapsed,
            "algorithm": key,
            "size": self.size,
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count: int, seed: int | None = None) -> np.ndarray:
        """Randomly remove up to ``wall_count`` interior walls.

        Only walls lying between two open cells in a straight line are removed,
        which can only add connections. Connectivity is verified afterwards.
        Raises ValueError/TypeError for invalid input or if the removal breaks
        connectivity.
        """
        grid, errors = to_grid(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        rows, cols = grid.shape
        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if grid[row, col] != WALL:
                    continue
                vertical = grid[row - 1, col] == PATH and grid[row + 1, col] == PATH
                horizontal = grid[row, col - 1] == PATH and grid[row, col + 1] == PATH
                if vertical or horizontal:
                    candidates.append((row, col))

        rng = np.random.default_rng(seed)
        chosen_count = min(int(wall_count), len(candidates))
        order = rng.permutation(len(candidates))[:chosen_count]

        before_reach, before_total = self._connectivity(grid)
        result = grid.copy()
        for index in order:
            row, col = candidates[int(index)]
            result[row, col] = PATH

        removed = int(np.count_nonzero(grid == WALL) - np.count_nonzero(result == WALL))
        if wall_count > 0 and removed == 0:
            raise ValueError("No removable walls found for the requested wall_count")
        if removed != chosen_count:
            raise RuntimeError("Wall removal verification failed: unexpected removal count")

        after_reach, after_total = self._connectivity(result)
        if before_reach == before_total and after_reach != after_total:
            raise RuntimeError("Wall removal broke maze connectivity")
        self.last_removed_walls = removed
        return result

    @staticmethod
    def _connectivity(grid: np.ndarray) -> tuple[int, int]:
        """Return (reachable open cells from first open cell, total open cells)."""
        open_positions = np.argwhere(grid == PATH)
        total = int(len(open_positions))
        if total == 0:
            return 0, 0
        seed = (int(open_positions[0][0]), int(open_positions[0][1]))
        return len(bfs_distances(grid, seed)), total

    def _error(self, message: str) -> dict:
        return {
            "success": False,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "size": None,
            "error": message,
        }
