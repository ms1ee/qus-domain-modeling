"""High-level maze generation facade.

Generates mazes with DFS or PRIM, supports a custom start point, computes an
end point (the open cell farthest from the start), and provides wall removal
post-processing that keeps the maze connected.
"""
from __future__ import annotations

import random
import time
from typing import Any, Dict, Optional, Tuple

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import (
    DEFAULT_START_POINT,
    GENERATION_ALGORITHMS,
    MIN_MAZE_DIMENSION,
    PATH,
    WALL,
    normalize_algorithm_name,
)
from utils.grid import (
    DIRECTIONS,
    bfs_distances,
    coerce_maze,
    count_components,
    in_bounds,
    normalize_point,
    padded_shape,
)


def parse_size(size: Any) -> Tuple[int, int]:
    """Parse an int or (rows, cols) size into validated dimensions.

    Raises:
        TypeError: if the size has the wrong type.
        ValueError: if a dimension is non-positive or below the minimum.
    """
    if isinstance(size, (bool, np.bool_)):
        raise TypeError("maze size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        dims = [int(size), int(size)]
    elif isinstance(size, (tuple, list, np.ndarray)) and len(size) == 2:
        dims = []
        for value in size:
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
                raise TypeError(f"maze dimensions must be integers, got {value!r}")
            dims.append(int(value))
    else:
        raise TypeError("maze size must be an integer or a (rows, cols) pair")
    for value in dims:
        if value <= 0:
            raise ValueError(f"maze dimensions must be positive, got {value}")
        if value < MIN_MAZE_DIMENSION:
            raise ValueError(
                f"maze dimensions must be at least {MIN_MAZE_DIMENSION}, got {value}"
            )
    return dims[0], dims[1]


def snap_to_cell(point: Any, cell_rows: int, cell_cols: int) -> Tuple[int, int]:
    """Map a matrix coordinate to the nearest carved cell index.

    Carved cells sit at odd matrix indices (2*i+1), so e.g. [0, 0] maps to
    cell (0, 0), which is matrix position [1, 1].
    """
    row, col = int(point[0]), int(point[1])
    c_row = min(max(round((row - 1) / 2), 0), cell_rows - 1)
    c_col = min(max(round((col - 1) / 2), 0), cell_cols - 1)
    return int(c_row), int(c_col)


def farthest_open_point(maze: np.ndarray, start: Any) -> list:
    """Return the [row, col] open cell farthest (in steps) from start."""
    distances = bfs_distances(maze, (int(start[0]), int(start[1])))
    best = max(distances.items(), key=lambda kv: (kv[1], kv[0][0], kv[0][1]))
    return [int(best[0][0]), int(best[0][1])]


class MazeGenerator:
    """Generates and post-processes mazes."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self.last_error: Optional[str] = None
        self.last_removed_count: int = 0

    def generate(self, algorithm: Any, size: Any, start_point: Any = None,
                 seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or (rows, cols).
            start_point: [row, col] starting position (default [0, 0]). It is
                snapped to the nearest carved cell; the snapped value is returned.
            seed: optional random seed for reproducible mazes.

        Returns:
            dict with keys: success (bool), error (str or None), algorithm,
            maze_matrix (uint8 ndarray with values 0/1 or None), start_point,
            end_point (both [row, col] lists or None), generation_time (seconds),
            generation_stats (dict).
        """
        failure = {
            "success": False,
            "error": None,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "generation_stats": {},
        }
        try:
            name = normalize_algorithm_name(algorithm, GENERATION_ALGORITHMS)
            failure["algorithm"] = name
            rows, cols = parse_size(size)
            requested = normalize_point(
                DEFAULT_START_POINT if start_point is None else start_point, "start_point"
            )
            if not in_bounds(requested, (rows, cols)):
                raise ValueError(
                    f"start_point {requested} is out of bounds for maze size {rows}x{cols}"
                )

            rng = random.Random(seed if seed is not None else self.seed)
            began = time.perf_counter()
            mr, mc = padded_shape(rows, cols)
            cell_rows, cell_cols = (mr - 1) // 2, (mc - 1) // 2
            start_cell = snap_to_cell(requested, cell_rows, cell_cols)

            if name == "dfs":
                grid, stats = generate_dfs_maze(rows, cols, start_cell, rng)
            else:
                grid, stats = generate_prim_maze(rows, cols, start_cell, rng)

            maze = np.ascontiguousarray(grid[:rows, :cols]).astype(np.uint8)
            start_out = [2 * start_cell[0] + 1, 2 * start_cell[1] + 1]
            end_out = farthest_open_point(maze, start_out)
            elapsed = time.perf_counter() - began
        except Exception as exc:  # graceful handling of all invalid inputs
            self.last_error = str(exc)
            failure["error"] = str(exc)
            return failure

        self.last_error = None
        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": start_out,
            "end_point": end_out,
            "generation_time": elapsed,
            "generation_stats": stats,
        }

    def remove_walls(self, maze_matrix: Any, wall_count: Any,
                     seed: Optional[int] = None) -> np.ndarray:
        """Randomly remove interior walls and verify connectivity.

        Only walls that separate at least two open cells are candidates, so the
        result stays connected. The number of removed walls is stored in
        `last_removed_count`. On invalid input an empty/unchanged copy is
        returned and `last_error` describes the problem.

        Args:
            maze_matrix: 2-D maze (0 = path, 1 = wall).
            wall_count: number of walls to try to remove (non-negative int).
            seed: optional random seed.

        Returns:
            optimized maze as a uint8 ndarray.
        """
        self.last_error = None
        self.last_removed_count = 0
        maze, err = coerce_maze(maze_matrix)
        if err is None and (
            isinstance(wall_count, (bool, np.bool_))
            or not isinstance(wall_count, (int, np.integer))
            or wall_count < 0
        ):
            err = f"wall_count must be a non-negative integer, got {wall_count!r}"
        if err is not None:
            self.last_error = err
            return np.zeros((0, 0), dtype=np.uint8) if maze is None else maze.copy()

        result = maze.copy()
        rows, cols = result.shape
        components_before = count_components(result)

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if result[row, col] == WALL:
                    open_sides = sum(
                        1 for d_row, d_col in DIRECTIONS
                        if result[row + d_row, col + d_col] == PATH
                    )
                    if open_sides >= 2:
                        candidates.append((row, col))

        rng = random.Random(seed if seed is not None else self.seed)
        rng.shuffle(candidates)
        selected = candidates[: int(wall_count)]
        for row, col in selected:
            result[row, col] = PATH

        components_after = count_components(result)
        if components_after > components_before:
            self.last_error = "connectivity verification failed after wall removal"
            return maze.copy()

        removed = int(np.count_nonzero(maze != result))
        self.last_removed_count = removed
        return result
