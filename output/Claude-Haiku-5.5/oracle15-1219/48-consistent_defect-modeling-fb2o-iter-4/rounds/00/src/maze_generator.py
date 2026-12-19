"""Maze generation facade (DFS and Prim) plus wall-removal post-processing.

Size convention: ``size`` is the side length of the returned matrix. The maze
contains ``(size - 1) // 2`` logical cells per side. For even sizes, one extra
wall row and column are appended at the bottom and right.

Start points passed to ``generate`` are logical cell coordinates
``[row, column]`` in ``[0, cells - 1]``. Returned start and end points are
matrix coordinates, ready to pass to the pathfinders.
"""
from __future__ import annotations

import random
import time
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import (
    count_open_components,
    parse_point,
    to_grid,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config


class MazeGenerator:
    """Generate mazes with DFS or Prim and optionally remove walls."""

    SUPPORTED_ALGORITHMS = ("dfs", "prim")

    def __init__(self, config: Optional[Config] = None, seed: Optional[int] = None) -> None:
        self.config = config if config is not None else Config()
        self.seed = seed
        self.rng = random.Random(seed)
        self.algorithm_name: Optional[str] = None

    @staticmethod
    def _failure(output: Dict[str, Any], message: str) -> Dict[str, Any]:
        output["error"] = message
        return output

    def generate(
        self,
        algorithm: Any,
        size: Any,
        start_point: Any = None,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Returns a dict with ``maze_matrix``, ``start_point``, ``end_point``,
        ``generation_time``, ``algorithm`` and ``error`` (None on success).
        """
        output: Dict[str, Any] = {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "error": None,
        }

        key = algorithm.strip().lower() if isinstance(algorithm, str) else ""
        if key not in self.SUPPORTED_ALGORITHMS:
            return self._failure(
                output, f"Unsupported algorithm '{algorithm}'. Choose from: dfs, prim."
            )

        if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            return self._failure(output, f"Maze size must be an integer, got {size!r}.")
        size = int(size)
        min_size = int(self.config.get("min_size", 3))
        max_size = int(self.config.get("max_size", 2001))
        if size < min_size:
            return self._failure(
                output, f"Maze size must be at least {min_size}; got {size}."
            )
        if size > max_size:
            return self._failure(
                output, f"Maze size must be at most {max_size}; got {size}."
            )

        cells = (size - 1) // 2
        if start_point is None:
            default = (
                self.config.default_start_dfs if key == "dfs" else self.config.default_start_prim
            )
            try:
                parse_point(default, "Default start point", (cells, cells))
                start_point = default
            except ValueError:
                start_point = [0, 0]
        try:
            start_row, start_col = parse_point(start_point, "Start point", (cells, cells))
        except ValueError as exc:
            return self._failure(output, str(exc))

        rng = random.Random(seed) if seed is not None else self.rng
        began = time.perf_counter()
        if key == "dfs":
            matrix = DFSGenerator(size, rng).generate((start_row, start_col))
        else:
            matrix = PrimGenerator(size, rng).generate((start_row, start_col))
        elapsed = time.perf_counter() - began

        end_row, end_col = cells - 1 - start_row, cells - 1 - start_col
        self.algorithm_name = key
        output.update(
            maze_matrix=matrix,
            start_point=[2 * start_row + 1, 2 * start_col + 1],
            end_point=[2 * end_row + 1, 2 * end_col + 1],
            generation_time=elapsed,
            algorithm=key,
        )
        return output

    def remove_walls(self, maze_matrix: Any, wall_count: Any) -> np.ndarray:
        """Remove about ``wall_count`` interior walls that sit between two passages.

        Only walls with open cells on opposite sides (horizontally or vertically)
        are candidates, so the boundary stays closed. Removal only opens
        passages, so connectivity is preserved; the result is verified anyway.

        Raises
        ------
        ValueError
            If the matrix or the wall count is invalid.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}.")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}.")
        grid = to_grid(maze_matrix)
        original = np.array(grid, copy=True)
        open_before = grid == 0
        rows, cols = grid.shape

        vertical = np.zeros(grid.shape, dtype=bool)
        horizontal = np.zeros(grid.shape, dtype=bool)
        if rows >= 3 and cols >= 3:
            vertical[1:-1, 1:-1] = open_before[:-2, 1:-1] & open_before[2:, 1:-1]
            horizontal[1:-1, 1:-1] = open_before[1:-1, :-2] & open_before[1:-1, 2:]
        candidates = (~open_before) & (vertical | horizontal)
        coords = np.argwhere(candidates)

        if len(coords) == 0 or wall_count == 0:
            return original

        count = min(int(wall_count), len(coords))
        chosen = self.rng.sample(range(len(coords)), count)
        result = np.array(grid, copy=True)
        for index in chosen:
            row, col = coords[index]
            result[row, col] = 0

        components_before = count_open_components(open_before)
        components_after = count_open_components(result == 0)
        if components_after > components_before:
            # Defensive: opening walls should never split regions; revert if it does.
            return original
        return result
