"""Maze generation facade: DFS/Prim generation, start/end selection and wall removal."""

import numbers
import random
import time
from typing import Any, Dict, Optional, Tuple

import numpy as np

from algorithms.common import (
    bfs_distances,
    count_components,
    normalize_algorithm,
    prepare_maze,
    to_coord,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import (
    DEFAULT_START_POINTS,
    GENERATOR_ALGORITHMS,
    MAX_MAZE_CELLS,
    PATH_VALUE,
    WALL_VALUE,
)


class MazeGenerator:
    """Generate mazes with DFS or Prim's algorithm and post-process them."""

    def __init__(self, seed: Optional[int] = None):
        """Create a generator; a seed makes the output reproducible."""
        self._rng = random.Random(seed)

    def generate(self, algorithm, size, start_point=None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square maze) or [rows, cols].
            start_point: optional [row, column]; defaults to [0, 0] for DFS and
                [1, 1] for Prim.

        Returns:
            dict with success, error, algorithm, maze_matrix, start_point,
            end_point, generation_time and shape. On failure maze_matrix is None
            and error describes the problem.
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "shape": None,
        }
        try:
            algo = normalize_algorithm(algorithm, GENERATOR_ALGORITHMS)
            rows, cols = self._normalize_size(size)
            start = self._resolve_start(algo, start_point, rows, cols)

            began = time.perf_counter()
            if algo == "dfs":
                grid, _ = generate_dfs_maze(rows, cols, start, self._rng)
                maze = grid.astype(np.uint8)
            else:
                grid, _ = generate_prim_maze(rows, cols, start, self._rng)
                maze = grid.astype(np.int32)
            elapsed = time.perf_counter() - began

            end = self._farthest_cell(maze, start)
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        result.update({
            "success": True,
            "algorithm": algo,
            "maze_matrix": maze,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "generation_time": float(elapsed),
            "shape": (rows, cols),
        })
        return result

    def remove_walls(self, maze_matrix, wall_count) -> np.ndarray:
        """Randomly open up to `wall_count` walls lying between two adjacent path cells.

        Only interior walls with path cells on opposite sides (vertical or
        horizontal) are candidates, so the number of removals equals the requested
        count whenever enough candidates exist. Connectivity is verified before
        and after removal.

        Returns:
            uint8 numpy array with the optimized maze (1 -> 0 for removed walls).

        Raises:
            TypeError / ValueError for invalid inputs.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, numbers.Integral):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        original = prepare_maze(maze_matrix)
        rows, cols = original.shape

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if original[row, col] != WALL_VALUE:
                    continue
                vertical = original[row - 1, col] == PATH_VALUE and original[row + 1, col] == PATH_VALUE
                horizontal = original[row, col - 1] == PATH_VALUE and original[row, col + 1] == PATH_VALUE
                if vertical or horizontal:
                    candidates.append((row, col))

        count = min(int(wall_count), len(candidates))
        chosen = self._rng.sample(candidates, count) if count > 0 else []

        optimized = original.copy()
        for row, col in chosen:
            optimized[row, col] = PATH_VALUE

        # Connectivity check: opening walls between path cells can never split a
        # component, so the component count must not increase.
        if count_components(optimized) > count_components(original):
            return original.copy()
        return optimized

    @staticmethod
    def _normalize_size(size) -> Tuple[int, int]:
        """Convert the size argument into (rows, cols) and validate it."""
        if isinstance(size, bool):
            raise TypeError("size must be an integer or a pair [rows, cols]")
        if isinstance(size, numbers.Integral):
            rows = cols = int(size)
        else:
            try:
                items = list(size)
            except TypeError as exc:
                raise TypeError("size must be an integer or a pair [rows, cols]") from exc
            if len(items) != 2:
                raise ValueError(f"size must contain exactly two values [rows, cols], got {len(items)}")
            for value in items:
                if isinstance(value, bool) or not isinstance(value, numbers.Integral):
                    raise TypeError(f"size values must be integers, got {value!r}")
            rows, cols = int(items[0]), int(items[1])
        if rows <= 0 or cols <= 0:
            raise ValueError(f"maze size must be positive, got ({rows}, {cols})")
        if rows * cols > MAX_MAZE_CELLS:
            raise ValueError(f"maze size ({rows}, {cols}) exceeds the limit of {MAX_MAZE_CELLS} cells")
        return rows, cols

    @staticmethod
    def _resolve_start(algo: str, start_point, rows: int, cols: int) -> Tuple[int, int]:
        """Return the start node, using the algorithm default when none is given."""
        if start_point is None:
            start = DEFAULT_START_POINTS[algo]
            if start[0] >= rows or start[1] >= cols:
                start = (0, 0)
            return start
        row, col = to_coord(start_point, "start_point")
        if not (0 <= row < rows and 0 <= col < cols):
            raise ValueError(f"start_point [{row}, {col}] is out of bounds for maze of shape ({rows}, {cols})")
        return row, col

    @staticmethod
    def _farthest_cell(maze: np.ndarray, start: Tuple[int, int]) -> Tuple[int, int]:
        """Return the open cell farthest (by BFS distance) from the start."""
        dist = bfs_distances(maze, start)
        return list(dist.keys())[-1]
