"""Maze generation facade with optional wall-removal post-processing."""
from __future__ import annotations

import numbers
import random
import time
from typing import Any, Dict, Optional

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from utils.grid_utils import (
    OPEN,
    WALL,
    as_binary_maze,
    count_open_components,
    open_neighbors,
)


class WallRemover:
    """Post-processing: removes interior walls to create loops (braided maze).

    Only walls touching at least two open cells are candidates, so every
    removal creates a passage. Connectivity is verified after removal.
    """

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = random.Random(seed)
        self.wall_count = 0
        self.last_removed_count = 0

    def remove(self, maze_matrix: Any, wall_count: Any) -> np.ndarray:
        """Return a new maze matrix with up to `wall_count` walls removed."""
        if isinstance(wall_count, bool) or not isinstance(wall_count, numbers.Integral):
            raise TypeError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        maze = as_binary_maze(maze_matrix)
        self.wall_count = int(wall_count)

        result = maze.copy()
        rows, cols = result.shape
        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if result[row, col] == WALL and len(open_neighbors(result, (row, col))) >= 2:
                    candidates.append((row, col))
        self.rng.shuffle(candidates)

        removed = 0
        for coord in candidates:
            if removed >= self.wall_count:
                break
            result[coord] = OPEN
            removed += 1

        # Verify connectivity: removals can only merge regions, never split them.
        if count_open_components(result) > count_open_components(maze):
            result = maze.copy()
            removed = 0

        self.last_removed_count = removed
        return result


class MazeGenerator:
    """Creates mazes with DFS or PRIM and optionally removes walls."""

    ALGORITHMS = ("dfs", "prim")

    def __init__(self, config: Any = None, seed: Optional[int] = None) -> None:
        self.config = config
        self.seed = seed
        self.generation_time = 0.0
        self.last_wall_removal = 0
        self._remover = WallRemover(seed=seed)

    def _default_start(self) -> Any:
        if self.config is not None and hasattr(self.config, "get"):
            return self.config.get("default_start_point", [0, 0])
        return [0, 0]

    def generate(
        self,
        algorithm: str,
        size: int,
        start_point: Any = None,
        wall_count: int = 0,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: number of cells per side (matrix side is 2*size+1).
            start_point: starting cell index [row, col], default [0, 0].
            wall_count: optional number of walls to remove afterwards.

        Returns:
            dict with success, error, maze_matrix, start_point, end_point,
            generation_time and walls_removed.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in self.ALGORITHMS:
            return self._error(f"unsupported algorithm {algorithm!r}; expected one of {self.ALGORITHMS}")
        if start_point is None:
            start_point = self._default_start()
        started = time.perf_counter()
        try:
            if name == "dfs":
                generator = DFSGenerator(size, start_point, seed=self.seed)
            else:
                generator = PrimGenerator(size, start_point, seed=self.seed)
            output = generator.generate()
            maze = output["maze_matrix"]
            removed = 0
            if wall_count:
                maze = self.remove_walls(maze, wall_count)
                removed = self._remover.last_removed_count
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))

        self.generation_time = time.perf_counter() - started
        self.last_wall_removal = removed
        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "size": generator.size,
            "maze_matrix": maze,
            "start_point": output["start_point"],
            "end_point": output["end_point"],
            "generation_time": self.generation_time,
            "walls_removed": removed,
        }

    def remove_walls(self, maze_matrix: Any, wall_count: int) -> np.ndarray:
        """Post-process a maze by removing up to `wall_count` walls."""
        result = self._remover.remove(maze_matrix, wall_count)
        self.last_wall_removal = self._remover.last_removed_count
        return result

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithm": None,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "walls_removed": 0,
        }
