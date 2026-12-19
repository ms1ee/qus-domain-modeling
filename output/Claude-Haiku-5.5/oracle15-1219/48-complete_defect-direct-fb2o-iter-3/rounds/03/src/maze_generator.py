"""Maze generation and wall-removal facade."""

import random
import time
from typing import Any, Dict, Optional, Tuple

import numpy as np

from algorithms import dfs_generator, prim_generator
from algorithms.common import check_maze_matrix, count_regions, farthest_cell, parse_point
from config import DEFAULT_START, PATH, SUPPORTED_GENERATORS, WALL, DIRECTIONS

GENERATORS = {
    "dfs": dfs_generator.generate_maze,
    "prim": prim_generator.generate_maze,
}


def _parse_size(size: Any) -> Tuple[int, int]:
    """Parse an int or [rows, cols] into a positive (rows, cols) tuple."""
    if isinstance(size, (list, tuple, np.ndarray)):
        values = list(size)
        if len(values) != 2:
            raise ValueError("size must be an integer or a [rows, cols] pair")
    else:
        values = [size, size]
    for value in values:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"maze size must be an integer, got {type(value).__name__}")
    rows, cols = int(values[0]), int(values[1])
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    return rows, cols


class MazeGenerator:
    """Generate mazes with DFS or Prim's algorithm and post-process them."""

    def generate(self, algorithm: Any, size: Any, start_point: Optional[Any] = None,
                 seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a perfect maze (fully connected, no cycles).

        Args:
            algorithm: "dfs" or "prim".
            size: Positive int (square) or [rows, cols].
            start_point: [row, col] start; defaults to [0, 0]. Odd coordinates are
                snapped down to the nearest cell coordinate.
            seed: Optional random seed for reproducibility.

        Returns:
            Dict with success, error, algorithm, size, maze_matrix (uint8 ndarray),
            start_point, end_point (farthest reachable cell), generation_time,
            wall_count and path_count. On failure maze_matrix is None.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in GENERATORS:
            return self._failure(f"unsupported algorithm {algorithm!r}; "
                                 f"choose from {SUPPORTED_GENERATORS}", name)
        try:
            rows, cols = _parse_size(size)
            start = DEFAULT_START if start_point is None else parse_point(start_point, "start_point")
            if not (0 <= start[0] < rows and 0 <= start[1] < cols):
                raise ValueError(f"start_point {list(start)} is out of bounds for maze of size {rows}x{cols}")
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), name)

        snapped = (start[0] - start[0] % 2, start[1] - start[1] % 2)
        rng = random.Random(seed)
        t0 = time.perf_counter()
        maze = GENERATORS[name](rows, cols, snapped, rng)
        elapsed = time.perf_counter() - t0
        end = farthest_cell(maze, snapped)

        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "size": [rows, cols],
            "maze_matrix": maze,
            "start_point": [snapped[0], snapped[1]],
            "end_point": [end[0], end[1]],
            "generation_time": elapsed,
            "wall_count": int(np.count_nonzero(maze == WALL)),
            "path_count": int(np.count_nonzero(maze == PATH)),
        }

    def remove_walls(self, maze_matrix: Any, wall_count: int,
                     seed: Optional[int] = None) -> np.ndarray:
        """Randomly remove interior walls and verify the result.

        Only interior walls that border at least two open cells are candidates,
        so the outer boundary is kept. Removing walls never disconnects open cells;
        connectivity is still verified.

        Args:
            maze_matrix: Original maze matrix.
            wall_count: Number of walls to remove (>= 0).
            seed: Optional random seed.

        Returns:
            New uint8 maze matrix with exactly wall_count fewer walls.

        Raises:
            TypeError: If wall_count is not an integer.
            ValueError: For invalid matrices, negative counts, or too few removable walls.
            RuntimeError: If post-removal verification fails.
        """
        error = check_maze_matrix(maze_matrix)
        if error:
            raise ValueError(error)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        rows, cols = maze.shape
        open_before = maze == PATH
        was_connected = count_regions(open_before) <= 1
        walls_before = int(np.count_nonzero(maze == WALL))

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] == WALL:
                    open_nb = sum(1 for dr, dc in DIRECTIONS
                                  if open_before[r + dr, c + dc])
                    if open_nb >= 2:
                        candidates.append((r, c))
        if wall_count > len(candidates):
            raise ValueError(f"cannot remove {wall_count} wall(s): only {len(candidates)} "
                             "removable interior wall(s) available")

        chosen = random.Random(seed).sample(candidates, wall_count)
        for r, c in chosen:
            maze[r, c] = PATH

        removed = walls_before - int(np.count_nonzero(maze == WALL))
        if removed != wall_count:
            raise RuntimeError(f"wall removal verification failed: expected {wall_count}, removed {removed}")
        if was_connected and count_regions(maze == PATH) > 1:
            raise RuntimeError("connectivity check failed after wall removal")
        return maze

    @staticmethod
    def _failure(message: str, name: Optional[str]) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithm": name,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "wall_count": 0,
            "path_count": 0,
        }
