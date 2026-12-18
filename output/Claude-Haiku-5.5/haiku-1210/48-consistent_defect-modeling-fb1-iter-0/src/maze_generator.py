"""Maze generation facade and wall-removal post-processing."""

from __future__ import annotations

import random
from typing import Optional

import numpy as np

from algorithms.common import bfs_distances, validate_maze_array
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config


class MazeGenerator:
    """Creates mazes with DFS or PRIM and post-processes them."""

    GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config or Config()
        self.name = "MazeGenerator"
        self.size = self.config.default_size
        self.start_point = None

    def generate(self, algorithm, size=None, start_point=None, seed=None) -> dict:
        """Generate a maze.

        algorithm: "dfs" or "prim". size: int or [rows, cols]; defaults to the
        configured size. start_point: [row, col] or None for the algorithm default.

        Returns a dict with keys: success, error, algorithm, maze_matrix,
        start_point, end_point, generation_time.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self.GENERATORS:
            return self._failure(
                f"Unsupported generation algorithm: {algorithm!r}. Use 'dfs' or 'prim'."
            )
        if size is None:
            size = self.config.default_size
        try:
            result = self.GENERATORS[key]().generate(size, start_point, seed)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), key)
        self.size = size
        self.start_point = result["start_point"]
        result.update({"success": True, "error": None, "algorithm": key})
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None) -> np.ndarray:
        """Remove up to wall_count walls that lie between two adjacent path cells.

        Removed walls change 1 to 0. Connectivity is verified: if any originally
        reachable cell became unreachable, the original maze is returned unchanged.

        Raises TypeError/ValueError for invalid inputs.
        """
        maze = validate_maze_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        result = np.array(maze, copy=True)
        rows, cols = result.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] != 1:
                    continue
                vertical = result[r - 1, c] == 0 and result[r + 1, c] == 0
                horizontal = result[r, c - 1] == 0 and result[r, c + 1] == 0
                if vertical or horizontal:
                    candidates.append((r, c))

        rng = random.Random(seed)
        count = min(int(wall_count), len(candidates))
        for r, c in rng.sample(candidates, count):
            result[r, c] = 0

        open_cells = np.argwhere(maze == 0)
        if open_cells.size:
            start = tuple(int(v) for v in open_cells[0])
            before = set(bfs_distances(maze, start))
            after = set(bfs_distances(result, start))
            if not before.issubset(after):
                return np.array(maze, copy=True)
        return result

    def _failure(self, message: str, algorithm=None) -> dict:
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
