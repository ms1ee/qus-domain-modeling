"""Maze generation facade plus wall-removal post-processing."""

from __future__ import annotations

import random
from typing import Optional

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config
from maze_utils import PATH_VALUE, WALL_VALUE, check_matrix_basic, count_components


class WallRemover:
    """Randomly removes walls that lie between two passable cells.

    Removing such a wall can only merge connected regions, so connectivity is
    never reduced; the component counts before and after are recorded for
    verification.
    """

    def __init__(self, wall_count: int = 0, seed: Optional[int] = None) -> None:
        self.wall_count = wall_count
        self._rng = random.Random(seed)
        self.components_before = 0
        self.components_after = 0
        self.removed = 0

    def remove(self, maze_matrix, wall_count: Optional[int] = None) -> np.ndarray:
        count = self.wall_count if wall_count is None else wall_count
        if isinstance(count, (bool, np.bool_)) or not isinstance(count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {count!r}")
        if count < 0:
            raise ValueError(f"wall_count must be non-negative, got {count}")
        error = check_matrix_basic(maze_matrix)
        if error is not None:
            raise ValueError(error)

        maze = np.array(maze_matrix, copy=True)
        rows, cols = maze.shape
        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if maze[row, col] != WALL_VALUE:
                    continue
                vertical = maze[row - 1, col] == PATH_VALUE and maze[row + 1, col] == PATH_VALUE
                horizontal = maze[row, col - 1] == PATH_VALUE and maze[row, col + 1] == PATH_VALUE
                if vertical or horizontal:
                    candidates.append((row, col))

        self.components_before = count_components(maze)
        k = min(int(count), len(candidates))
        chosen = self._rng.sample(candidates, k) if k > 0 else []
        for row, col in chosen:
            maze[row, col] = PATH_VALUE
        self.removed = len(chosen)
        self.components_after = count_components(maze)
        if self.components_after > self.components_before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")
        return maze


class MazeGenerator:
    """Public entry point for generating and post-processing mazes."""

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config if config is not None else Config()
        self.size = tuple(self.config.default_size)
        self.start_point = list(self.config.default_start_dfs)

    def generate(self, algorithm, size=None, start_point=None, seed: Optional[int] = None) -> dict:
        """Generate a maze with "dfs" or "prim".

        Returns a dict with keys maze_matrix, start_point, end_point, generation_time,
        algorithm and error (None on success).
        """
        key = str(algorithm).strip().lower() if algorithm is not None else ""
        try:
            if key == "dfs":
                generator = DFSGenerator(seed)
                default_start = self.config.default_start_dfs
            elif key == "prim":
                generator = PrimGenerator(seed)
                default_start = self.config.default_start_prim
            else:
                return self._error(key, f"unknown generation algorithm {algorithm!r}; use 'dfs' or 'prim'")
            if size is None:
                size = self.config.default_size
            if start_point is None:
                start_point = default_start
            result = generator.generate(size, start_point)
        except ValueError as exc:
            return self._error(key, str(exc))
        except Exception as exc:  # pragma: no cover - defensive
            return self._error(key, f"unexpected generation error: {exc}")
        return {
            "maze_matrix": result.maze_matrix,
            "start_point": result.start_point,
            "end_point": result.end_point,
            "generation_time": result.generation_time,
            "algorithm": key,
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed: Optional[int] = None) -> np.ndarray:
        """Remove about ``wall_count`` walls between passable cells; returns a new matrix.

        Raises ValueError with a descriptive message on invalid input.
        """
        return WallRemover(seed=seed).remove(maze_matrix, wall_count)

    @staticmethod
    def _error(key: str, message: str) -> dict:
        return {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": key,
            "error": message,
        }
