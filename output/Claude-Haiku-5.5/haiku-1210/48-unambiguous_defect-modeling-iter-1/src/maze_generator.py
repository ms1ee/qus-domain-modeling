"""Maze generation facade plus wall-removal post-processing."""

from __future__ import annotations

import random
from time import perf_counter
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import (
    connect_point_to_maze,
    count_components,
    farthest_point,
    is_int_value,
    normalize_maze,
    normalize_point,
    normalize_size,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config

SUPPORTED_GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}


class WallRemover:
    """Post-processes a maze by opening randomly chosen interior walls.

    Only walls with open cells on two opposite sides are removed, so each removal
    creates a loop without splitting the maze. Connectivity is verified afterwards.

    Attributes:
        wall_count: requested number of walls to remove.
        removed_walls: number of walls actually removed.
    """

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self.wall_count = 0
        self.removed_walls = 0
        self._rng = rng or random.Random()

    def remove(self, maze_matrix, wall_count) -> np.ndarray:
        """Return a copy of the maze with up to ``wall_count`` walls removed.

        Raises:
            ValueError: for invalid maze matrices or wall counts.
        """
        maze = normalize_maze(maze_matrix)
        if not is_int_value(wall_count) or wall_count < 0:
            raise ValueError("wall_count must be a non-negative integer")
        self.wall_count = int(wall_count)

        rows, cols = maze.shape
        before, _ = count_components(maze.tolist())
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] != 1:
                    continue
                vertical = maze[r - 1, c] == 0 and maze[r + 1, c] == 0
                horizontal = maze[r, c - 1] == 0 and maze[r, c + 1] == 0
                if vertical or horizontal:
                    candidates.append((r, c))
        self._rng.shuffle(candidates)
        selected = candidates[:self.wall_count]

        result = maze.copy()
        for r, c in selected:
            result[r, c] = 0

        after, _ = count_components(result.tolist())
        if after > before:
            raise ValueError("wall removal would disconnect the maze; no changes applied")

        self.removed_walls = int(np.count_nonzero(maze) - np.count_nonzero(result))
        return result


class MazeGenerator:
    """Generates mazes with DFS or Prim and post-processes them.

    Attributes:
        size: actual ``(rows, cols)`` of the last generated maze.
        start_point: start coordinate of the last generated maze.
        generation_time: seconds spent in the last generation.
        algorithm: name of the last algorithm used.
    """

    def __init__(self, config: Optional[Config] = None, seed: Optional[int] = None) -> None:
        self.config = config if config is not None else Config()
        self._rng = random.Random(seed if seed is not None
                                  else self.config.get("random_seed"))
        self.size = None
        self.start_point = None
        self.generation_time = 0.0
        self.algorithm = None
        self.last_removed_walls = 0

    def generate(self, algorithm, size, start_point=None, seed=None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or ``(rows, cols)``; even values are increased to odd.
            start_point: ``[row, col]``, default from config (``[0, 0]``).
            seed: optional random seed for reproducible output.

        Returns:
            dict with ``maze_matrix``, ``start_point``, ``end_point``,
            ``generation_time``, ``algorithm``, ``size``, ``success`` and ``error``.
        """
        result: Dict[str, Any] = {
            "success": False,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "size": None,
            "error": None,
        }
        try:
            key = str(algorithm).strip().lower() if algorithm is not None else ""
            if key not in SUPPORTED_GENERATORS:
                raise ValueError(f"unsupported algorithm {algorithm!r}; choose from dfs, prim")
            rows, cols = normalize_size(size)
            if start_point is None:
                start_point = self.config.get("default_start_point", [0, 0])
            start = normalize_point(start_point, (rows, cols), "start_point")
            if seed is not None and not is_int_value(seed):
                raise ValueError("seed must be an integer or None")
            rng = random.Random(seed) if seed is not None else self._rng

            generator = SUPPORTED_GENERATORS[key]()
            began = perf_counter()
            maze = generator.generate(rows, cols, start, rng)
            connect_point_to_maze(maze, start)
            end = farthest_point(maze, start)
            elapsed = perf_counter() - began

            self.size = (rows, cols)
            self.start_point = start
            self.generation_time = elapsed
            self.algorithm = key
            result.update({
                "success": True,
                "maze_matrix": maze,
                "start_point": start,
                "end_point": end,
                "generation_time": elapsed,
                "algorithm": key,
                "size": (rows, cols),
            })
        except (ValueError, TypeError) as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count) -> np.ndarray:
        """Remove up to ``wall_count`` walls from a maze and return the new matrix.

        Raises:
            ValueError: if the maze or ``wall_count`` is invalid.
        """
        remover = WallRemover(self._rng)
        result = remover.remove(maze_matrix, wall_count)
        self.last_removed_walls = remover.removed_walls
        return result
