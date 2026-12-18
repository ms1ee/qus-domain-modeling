"""Maze generation facade and post-processing (wall removal)."""

from __future__ import annotations

import operator
import random
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    WALL_VALUE,
    ensure_binary,
    flood_fill,
    open_grid_of,
    to_maze_array,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze


def _failure(algorithm: str, message: str) -> Dict[str, Any]:
    return {
        "success": False,
        "error": message,
        "algorithm": algorithm,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
    }


def remove_random_walls(
    maze_matrix: Any, wall_count: Any, seed: Optional[int] = None
) -> np.ndarray:
    """Randomly open walls that lie between two adjacent path cells.

    Removes exactly ``min(wall_count, available_candidates)`` walls (1 becomes 0).
    Connectivity of the start component is verified after removal.

    Raises:
        ValueError: for invalid matrices or negative/non-integer wall counts.
    """
    arr = to_maze_array(maze_matrix)
    ensure_binary(arr)
    if isinstance(wall_count, bool):
        raise ValueError("wall_count must be an integer")
    try:
        count = operator.index(wall_count)
    except TypeError as exc:
        raise ValueError(f"wall_count must be an integer, got {wall_count!r}") from exc
    if count < 0:
        raise ValueError(f"wall_count must be non-negative, got {count}")

    height, width = arr.shape
    grid = arr.tolist()
    candidates = []
    for r in range(height):
        for c in range(width):
            if grid[r][c] != WALL_VALUE:
                continue
            horizontal = 0 < c < width - 1 and grid[r][c - 1] == PATH_VALUE and grid[r][c + 1] == PATH_VALUE
            vertical = 0 < r < height - 1 and grid[r - 1][c] == PATH_VALUE and grid[r + 1][c] == PATH_VALUE
            if horizontal or vertical:
                candidates.append((r, c))

    rng = random.Random(seed)
    chosen = rng.sample(candidates, min(count, len(candidates))) if candidates else []
    result = arr.copy()
    for r, c in chosen:
        result[r, c] = PATH_VALUE

    open_before = open_grid_of(arr)
    open_after = open_grid_of(result)
    starts = [(r, c) for r in range(height) for c in range(width) if open_before[r][c]]
    if starts:
        origin = starts[0]
        if not flood_fill(open_before, origin).issubset(flood_fill(open_after, origin)):
            # Opening walls can never disconnect cells; keep original as a safeguard.
            return arr.copy()
    return result


class MazeGenerator:
    """Front-end for DFS and Prim maze generation plus wall removal."""

    SUPPORTED_ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self.algorithm_name: str = ""
        self.last_generation_time: float = 0.0

    def generate(
        self,
        algorithm: Any,
        size: Any,
        start_point: Any = None,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: optional [row, col]; defaults to [0, 0] (DFS) or [1, 1] (Prim).
            seed: optional random seed for reproducible mazes.

        Returns:
            Dict with success, error, maze_matrix, start_point, end_point,
            generation_time and algorithm.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else ""
        if name not in self.SUPPORTED_ALGORITHMS:
            return _failure(
                str(algorithm), f"unsupported algorithm {algorithm!r}; choose from dfs, prim"
            )
        run_seed = seed if seed is not None else self._rng.getrandbits(32)
        try:
            if name == "dfs":
                result = generate_dfs_maze(size, start_point, seed=run_seed)
            else:
                result = generate_prim_maze(size, start_point, seed=run_seed)
        except (ValueError, TypeError) as exc:
            return _failure(name, str(exc))
        self.algorithm_name = name
        self.last_generation_time = result["generation_time"]
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(
        self, maze_matrix: Any, wall_count: Any, seed: Optional[int] = None
    ) -> np.ndarray:
        """Remove ``wall_count`` walls between adjacent path cells (see module doc)."""
        run_seed = seed if seed is not None else self._rng.getrandbits(32)
        return remove_random_walls(maze_matrix, wall_count, seed=run_seed)
