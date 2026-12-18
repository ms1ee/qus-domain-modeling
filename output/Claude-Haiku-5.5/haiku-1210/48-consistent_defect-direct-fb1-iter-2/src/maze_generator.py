"""Maze generation facade: DFS/Prim generation and wall removal."""

import random
import time
from typing import Any, Dict, Optional

import numpy as np

import config
from algorithms.common import (
    PATH_VALUE,
    WALL_VALUE,
    check_in_bounds,
    check_maze_matrix,
    count_components,
    parse_point,
    parse_size,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze

_SUPPORTED = ("dfs", "prim")


def _normalize_algorithm(algorithm: Any) -> str:
    if not isinstance(algorithm, str):
        raise TypeError("algorithm must be a string: 'dfs' or 'prim'")
    key = algorithm.strip().lower()
    if key not in _SUPPORTED:
        raise ValueError(f"Unsupported generation algorithm '{algorithm}'. Supported: dfs, prim")
    return key


class MazeGenerator:
    """Generates mazes and post-processes them by removing walls."""

    def generate(
        self,
        algorithm: str,
        size: Any,
        start_point: Any = None,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: [row, col]; defaults to [0,0] for DFS and [1,1] for Prim.
            seed: optional random seed.

        Returns:
            dict with keys success, error, algorithm, size, maze_matrix,
            start_point, end_point and generation_time (seconds).
        """
        try:
            key = _normalize_algorithm(algorithm)
            rows, cols = parse_size(size)
            default = config.DEFAULT_START_POINTS[key]
            start = parse_point(default if start_point is None else start_point, "start_point")
            check_in_bounds(start, rows, cols, "start_point")
            rng = random.Random(seed)
            began = time.perf_counter()
            if key == "dfs":
                maze, start_used, end = generate_dfs_maze(rows, cols, start, rng)
            else:
                maze, start_used, end = generate_prim_maze(rows, cols, start, rng)
            elapsed = time.perf_counter() - began
        except Exception as exc:  # return meaningful errors instead of crashing
            return {
                "success": False,
                "error": str(exc),
                "algorithm": algorithm,
                "size": size,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
            }

        return {
            "success": True,
            "error": None,
            "algorithm": key,
            "size": [rows, cols],
            "maze_matrix": maze,
            "start_point": [start_used[0], start_used[1]],
            "end_point": [end[0], end[1]],
            "generation_time": elapsed,
        }

    def remove_walls(
        self,
        maze_matrix: Any,
        wall_count: int,
        seed: Optional[int] = None,
    ) -> np.ndarray:
        """Remove up to wall_count walls that sit between two adjacent path cells.

        Removing such walls never disconnects the maze, which is verified by
        comparing connected-component counts before and after removal.

        Raises:
            TypeError / ValueError with a descriptive message on invalid input.
        """
        m = check_maze_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be a non-negative integer")
        if wall_count < 0:
            raise ValueError("wall_count must be a non-negative integer")

        rows, cols = m.shape
        candidates = []
        for r in range(rows):
            for c in range(cols):
                if m[r, c] != WALL_VALUE:
                    continue
                horizontal = 0 < c < cols - 1 and m[r, c - 1] == PATH_VALUE and m[r, c + 1] == PATH_VALUE
                vertical = 0 < r < rows - 1 and m[r - 1, c] == PATH_VALUE and m[r + 1, c] == PATH_VALUE
                if horizontal or vertical:
                    candidates.append((r, c))

        k = min(int(wall_count), len(candidates))
        rng = random.Random(seed)
        chosen = rng.sample(candidates, k) if k > 0 else []

        result = m.copy()
        before = count_components(m)
        for r, c in chosen:
            result[r, c] = PATH_VALUE
        # Connectivity verification: removing walls cannot split regions.
        if count_components(result) > before:
            return m.copy()
        return result
