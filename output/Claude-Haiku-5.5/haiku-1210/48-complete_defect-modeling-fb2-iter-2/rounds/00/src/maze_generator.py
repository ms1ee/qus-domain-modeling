"""Maze generation facade and post-processing (wall removal)."""

import random
import time
from numbers import Integral
from typing import Any, Dict, Optional

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_validator import (
    NEIGHBOR_OFFSETS,
    check_in_bounds,
    count_open_regions,
    parse_point,
    to_binary_array,
)

GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}
SUPPORTED_ALGORITHMS = tuple(GENERATORS)
MIN_SIZE = 3


def _normalize_algorithm(algorithm: Any) -> str:
    if not isinstance(algorithm, str):
        raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
    key = algorithm.strip().lower()
    if key not in GENERATORS:
        raise ValueError(
            f"unsupported generation algorithm '{algorithm}'; choose from {', '.join(SUPPORTED_ALGORITHMS)}"
        )
    return key


def _parse_size(size: Any):
    """Return (rows, cols) for an int or a (rows, cols) pair."""
    if isinstance(size, bool):
        raise TypeError("size must be an integer or a (rows, cols) pair, not bool")
    if isinstance(size, Integral):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple)) and len(size) == 2 and all(
        isinstance(v, Integral) and not isinstance(v, bool) for v in size
    ):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise TypeError("size must be an integer or a (rows, cols) pair of integers")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got ({rows}, {cols})")
    if rows < MIN_SIZE or cols < MIN_SIZE:
        raise ValueError(f"maze size must be at least {MIN_SIZE}x{MIN_SIZE}, got ({rows}, {cols})")
    return rows, cols


def _has_open_neighbor(grid: np.ndarray, row: int, col: int) -> bool:
    return any(grid[row + d_row, col + d_col] == 0 for d_row, d_col in NEIGHBOR_OFFSETS)


class MazeGenerator:
    """Generates mazes and removes walls from existing mazes."""

    def __init__(self):
        self.name = "MazeGenerator"
        self.size: Optional[tuple] = None
        self.memory = []
        self.last_removed_count = 0

    def generate(
        self,
        algorithm: str,
        size: Any,
        start_point: Optional[Any] = None,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: maze dimensions, an int or (rows, cols).
            start_point: [row, col] starting position (default [0, 0]).
                It is snapped to the carved cell grid at or above-left of it.
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys: success, algorithm, maze_matrix (numpy.ndarray uint8),
            start_point, end_point ([row, col] lists), generation_time (seconds),
            size, error (None or message).
        """
        try:
            key = _normalize_algorithm(algorithm)
            rows, cols = _parse_size(size)
            start_input = [0, 0] if start_point is None else start_point
            start = parse_point(start_input, "start_point")
            check_in_bounds(start, rows, cols, "start_point")
            if seed is not None and (isinstance(seed, bool) or not isinstance(seed, Integral)):
                raise TypeError("seed must be an integer or None")

            cell_rows = (rows - 1) // 2
            cell_cols = (cols - 1) // 2
            start_cell = (
                min(start[0] // 2, cell_rows - 1),
                min(start[1] // 2, cell_cols - 1),
            )
            generator = GENERATORS[key]()
            rng = random.Random(seed)
            began = time.perf_counter()
            maze = generator.generate(cell_rows, cell_cols, start_cell, rng)
            elapsed = time.perf_counter() - began
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "algorithm": algorithm,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "size": None,
                "error": str(exc),
            }

        start_pt = [2 * start_cell[0] + 1, 2 * start_cell[1] + 1]
        end_pt = [2 * (cell_rows - 1) + 1, 2 * (cell_cols - 1) + 1]
        self.size = (rows, cols)
        self.memory = list(generator.memory)
        return {
            "success": True,
            "algorithm": key,
            "maze_matrix": maze,
            "start_point": start_pt,
            "end_point": end_pt,
            "generation_time": elapsed,
            "size": (rows, cols),
            "error": None,
        }

    def remove_walls(self, maze_matrix: Any, wall_count: int, seed: Optional[int] = None) -> np.ndarray:
        """Randomly open up to ``wall_count`` interior walls.

        A wall is opened only when it touches at least one open cell, which
        keeps every open region connected. The connectivity is verified after
        the removal. The original matrix is not modified.

        Raises:
            TypeError / ValueError for invalid matrices or wall counts.
        """
        grid = to_binary_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, Integral):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = grid.shape
        self.last_removed_count = 0
        if rows < 3 or cols < 3:
            return grid

        regions_before = count_open_regions(grid)
        candidates = [
            (int(r), int(c))
            for r, c in np.argwhere(grid == 1)
            if 0 < r < rows - 1 and 0 < c < cols - 1
        ]
        rng = random.Random(seed)
        rng.shuffle(candidates)

        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            if _has_open_neighbor(grid, row, col):
                grid[row, col] = 0
                removed += 1

        regions_after = count_open_regions(grid)
        if regions_after > regions_before:
            raise RuntimeError("wall removal broke maze connectivity")

        self.last_removed_count = removed
        return grid
