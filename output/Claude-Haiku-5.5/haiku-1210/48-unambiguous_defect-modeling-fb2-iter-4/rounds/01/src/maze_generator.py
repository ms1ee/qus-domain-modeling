"""Unified maze generation facade (DFS and Prim algorithms)."""
from __future__ import annotations

import random
import time
from typing import Any, Dict, Optional, Sequence

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from common import OPEN, WALL, DIRECTIONS, bfs_distances, count_regions, is_connected
from common import parse_point, validate_maze_matrix
from config import Config


class MazeGenerator:
    """Generates perfect mazes and performs wall-removal post-processing.

    Maze size ``size`` is the number of cells per side; the resulting
    matrix has shape (2*size+1, 2*size+1). ``start_point`` is given in
    matrix coordinates [row, col]; it is snapped to the nearest cell centre
    (a cell is at odd row/col indices), and the snapped start is returned.
    The end point is the open cell farthest (in steps) from the start.
    """

    ALGORITHMS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, config: Optional[Config] = None, seed: Optional[int] = None):
        self.config = config if config is not None else Config()
        self.seed = seed
        self.name = "MazeGenerator"
        self.size = 0
        self.memory: list = []
        self.last_removed_count = 0

    def generate(
        self,
        algorithm: str,
        size: int,
        start_point: Sequence[int] = (0, 0),
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: number of cells per side (positive integer).
            start_point: [row, col] start in matrix coordinates, default [0, 0].
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys: success, algorithm, size, maze_matrix, start_point,
            end_point, generation_time, error.
        """
        key = algorithm.lower().strip() if isinstance(algorithm, str) else None
        if key not in self.ALGORITHMS:
            return self._failure(f"unsupported algorithm {algorithm!r}; expected 'dfs' or 'prim'")

        if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            return self._failure(f"maze size must be an integer, got {size!r}")
        size = int(size)
        if size < 1:
            return self._failure(f"maze size must be a positive integer, got {size}")
        max_size = self.config.get("max_size", 500)
        if size > max_size:
            return self._failure(f"maze size {size} exceeds the configured maximum {max_size}")

        try:
            start = parse_point(start_point, (2 * size + 1, 2 * size + 1), "start point")
        except ValueError as exc:
            return self._failure(str(exc))

        cell = (min(start[0] // 2, size - 1), min(start[1] // 2, size - 1))
        use_seed = seed if seed is not None else self.seed
        generator = self.ALGORITHMS[key](size, seed=use_seed)

        try:
            t_start = time.perf_counter()
            maze = generator.generate(cell)
            elapsed = time.perf_counter() - t_start
        except (ValueError, RuntimeError) as exc:
            return self._failure(f"maze generation failed: {exc}")

        start_matrix = (2 * cell[0] + 1, 2 * cell[1] + 1)
        dist = bfs_distances(maze, start_matrix)
        end_flat = int(np.argmax(dist))
        end_row, end_col = np.unravel_index(end_flat, dist.shape)

        self.size = size
        self.memory = list(generator.memory)
        return {
            "success": True,
            "algorithm": key,
            "size": size,
            "maze_matrix": maze,
            "start_point": [int(start_matrix[0]), int(start_matrix[1])],
            "end_point": [int(end_row), int(end_col)],
            "generation_time": float(elapsed),
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count: int, seed: Optional[int] = None) -> np.ndarray:
        """Randomly remove interior walls to create loops.

        Only interior walls that are adjacent to at least two open cells are
        candidates, so the outer border is never opened. Removing walls never
        disconnects a maze, and connectivity is verified afterwards.

        Args:
            maze_matrix: original maze (0 = path, 1 = wall).
            wall_count: number of walls to remove (non-negative integer).
            seed: optional random seed.

        Returns:
            A new maze matrix with walls removed (the input is not modified).

        Raises:
            ValueError: for invalid inputs.
            RuntimeError: if post-removal verification fails.
        """
        maze = validate_maze_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = maze.shape
        result = maze.copy()
        self.last_removed_count = 0
        if rows < 3 or cols < 3:
            return result

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if maze[row, col] != WALL:
                    continue
                open_neighbors = sum(
                    1 for d_row, d_col in DIRECTIONS if maze[row + d_row, col + d_col] == OPEN
                )
                if open_neighbors >= 2:
                    candidates.append((row, col))

        rng = random.Random(seed if seed is not None else self.seed)
        k = min(int(wall_count), len(candidates))
        for row, col in rng.sample(candidates, k):
            result[row, col] = OPEN

        removed = int(np.count_nonzero(maze == WALL) - np.count_nonzero(result == WALL))
        if removed != k:
            raise RuntimeError(f"wall removal verification failed: expected {k}, removed {removed}")
        if count_regions(result) > count_regions(maze):
            raise RuntimeError("wall removal broke maze connectivity")

        self.last_removed_count = removed
        return result

    def _failure(self, message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "algorithm": None,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": message,
        }
