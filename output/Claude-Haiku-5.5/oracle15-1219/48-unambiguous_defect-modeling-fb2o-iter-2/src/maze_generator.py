"""Maze generation facade: dispatches to DFS / Prim generators and removes walls."""
from __future__ import annotations

import random
from typing import Any, Dict, Optional

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config
from maze_common import (
    OPEN,
    WALL,
    coerce_point,
    count_components,
    ensure_grid,
)


class MazeGenerator:
    """Public entry point for maze generation and wall removal."""

    ALGORITHMS = ("dfs", "prim")

    def __init__(self, config: Optional[Config] = None, seed: Optional[int] = None) -> None:
        self.config = config if config is not None else Config()
        start = coerce_point(self.config.get("default_start_point", [0, 0]))
        self.default_start_point = list(start) if start is not None else [0, 0]
        if seed is None:
            seed = self.config.get("random_seed")
        self.rng = random.Random(seed)
        self.algorithm: Optional[str] = None
        self.last_removed_count = 0
        self._dfs = DFSGenerator(self.rng)
        self._prim = PrimGenerator(self.rng)

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }

    def generate(self, algorithm: str, size: Any = None, start_point: Any = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: integer n (n x n) or (rows, cols); defaults to config default_size.
            start_point: [row, col] start (matrix coordinates); defaults to config.

        Returns dict with keys: success, error, algorithm, maze_matrix,
        start_point, end_point, generation_time. Never raises for bad input.
        """
        if not isinstance(algorithm, str) or algorithm.strip().lower() not in self.ALGORITHMS:
            return self._failure(f"unsupported algorithm {algorithm!r}; choose from {list(self.ALGORITHMS)}")
        name = algorithm.strip().lower()
        if size is None:
            size = self.config.get("default_size", [21, 21])
        if start_point is None:
            start_point = self.default_start_point
        generator = self._dfs if name == "dfs" else self._prim
        try:
            result = generator.generate(size, start_point)
        except (ValueError, TypeError) as exc:
            return self._failure(str(exc))
        self.algorithm = name
        result.update({"success": True, "error": None, "algorithm": name})
        return result

    def remove_walls(self, maze_matrix: Any, wall_count: Any) -> np.ndarray:
        """Remove up to `wall_count` interior walls.

        Preferred candidates are walls whose opposite neighbours are both open (removing
        them creates loops). If there are not enough, walls adjacent to an open cell are
        used (opening them keeps the maze connected). Connectivity is verified afterwards.

        wall_count may be an int or an integral float. Raises ValueError for invalid
        input; returns a new uint8 matrix otherwise.
        """
        grid = ensure_grid(maze_matrix)
        if isinstance(wall_count, float) and wall_count.is_integer():
            wall_count = int(wall_count)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        if not np.isin(grid, [0, 1]).all():
            raise ValueError("maze_matrix must contain only 0 (wall) and 1 (path) values")

        components_before = count_components(grid)
        result = grid.astype(np.uint8, copy=True)
        rows, cols = result.shape
        primary = []
        secondary = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] != WALL:
                    continue
                vertical = result[r - 1, c] == OPEN and result[r + 1, c] == OPEN
                horizontal = result[r, c - 1] == OPEN and result[r, c + 1] == OPEN
                if vertical or horizontal:
                    primary.append((r, c))
                elif any(
                    result[nr, nc] == OPEN
                    for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1))
                ):
                    secondary.append((r, c))
        self.rng.shuffle(primary)
        self.rng.shuffle(secondary)
        selected = (primary + secondary)[: int(wall_count)]

        walls_before = int(np.count_nonzero(result == WALL))
        for r, c in selected:
            result[r, c] = OPEN
        walls_after = int(np.count_nonzero(result == WALL))

        removed = walls_before - walls_after
        if removed != len(selected):
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if count_components(result) > components_before:
            raise RuntimeError("wall removal verification failed: maze connectivity was broken")
        self.last_removed_count = removed
        return result
