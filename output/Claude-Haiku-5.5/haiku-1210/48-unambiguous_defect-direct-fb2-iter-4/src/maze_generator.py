"""Maze generation facade and post-processing (wall removal)."""

import time
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.grid_utils import (
    PATH,
    WALL,
    bfs_distances,
    count_components,
    count_open_cells,
    open_neighbors,
    to_point,
)
from algorithms.prim_generator import generate_prim_maze
from config import (
    ALGORITHM_ALIASES,
    DEFAULT_START_POINT,
    MAX_MAZE_SIZE,
    MIN_MAZE_SIZE,
)
from maze_validator import MazeValidator

GENERATORS = {
    "dfs": generate_dfs_maze,
    "prim": generate_prim_maze,
}


def normalize_generator_name(algorithm: Any) -> str:
    """Return 'dfs' or 'prim' for a user supplied algorithm name."""
    if not isinstance(algorithm, str):
        raise TypeError("algorithm must be a string: 'dfs' or 'prim'")
    key = ALGORITHM_ALIASES.get(algorithm.strip().lower(), algorithm.strip().lower())
    if key not in GENERATORS:
        raise ValueError(
            f"unsupported generation algorithm '{algorithm}'; expected 'dfs' or 'prim'"
        )
    return key


def normalize_size(size: Any) -> Tuple[int, int]:
    """Convert size (int or (rows, cols)) to odd (rows, cols) matrix dimensions.

    Even dimensions are increased by one so that the cell-grid structure fits.
    """
    if isinstance(size, bool):
        raise TypeError("size must be an integer or a pair (rows, cols)")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        rows, cols = size
        for value in (rows, cols):
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise TypeError("size values must be integers")
        rows, cols = int(rows), int(cols)
    else:
        raise TypeError("size must be an integer or a pair (rows, cols)")

    for value in (rows, cols):
        if value < MIN_MAZE_SIZE:
            raise ValueError(
                f"maze size must be a positive integer of at least {MIN_MAZE_SIZE}, got {value}"
            )
        if value > MAX_MAZE_SIZE:
            raise ValueError(f"maze size must not exceed {MAX_MAZE_SIZE}, got {value}")
    if rows % 2 == 0:
        rows += 1
    if cols % 2 == 0:
        cols += 1
    return rows, cols


def normalize_start_point(start_point: Any, rows: int, cols: int) -> Tuple[int, int]:
    """Validate the start point and snap it to the nearest cell position (even row/col)."""
    r, c = to_point(start_point, "start_point")
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"start_point {[r, c]} is out of bounds for maze of shape ({rows}, {cols})"
        )
    return r - r % 2, c - c % 2


def farthest_point(maze: np.ndarray, start: Tuple[int, int]) -> Tuple[int, int]:
    """Return the open cell farthest (in steps) from start."""
    distances = bfs_distances(maze, start)
    return max(distances.items(), key=lambda item: item[1])[0]


class MazeGenerator:
    """Generates mazes and post-processes them."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.validator = MazeValidator()
        self.last_error: Optional[str] = None
        self.last_removed_walls = 0

    def generate(self, algorithm: str, size: Any,
                 start_point: Optional[Sequence[int]] = None,
                 seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) matrix dimensions (even values become odd).
            start_point: [row, column] start; defaults to [0, 0]. Odd coordinates
                are snapped down to the nearest passage cell.
            seed: optional seed for a reproducible maze.

        Returns:
            dict with success, algorithm, maze_matrix (uint8 0/1), start_point,
            end_point, generation_time, stats and error.
        """
        began = time.perf_counter()
        try:
            name = normalize_generator_name(algorithm)
            rows, cols = normalize_size(size)
            start_req = DEFAULT_START_POINT if start_point is None else start_point
            sr, sc = normalize_start_point(start_req, rows, cols)
            rng = self.rng if seed is None else np.random.default_rng(seed)
            cell_rows, cell_cols = (rows + 1) // 2, (cols + 1) // 2
            maze, gen_stats = GENERATORS[name](cell_rows, cell_cols, (sr // 2, sc // 2), rng)
            maze = maze.astype(np.uint8)
            end = farthest_point(maze, (sr, sc))
        except Exception as exc:  # the program must never crash on bad input
            self.last_error = str(exc)
            return {
                "success": False,
                "algorithm": algorithm,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": time.perf_counter() - began,
                "stats": {},
                "error": str(exc),
            }

        elapsed = time.perf_counter() - began
        self.last_error = None
        stats = {
            "maze_shape": [rows, cols],
            "total_cells": int(maze.size),
            "open_cells": count_open_cells(maze),
            "wall_cells": int(maze.size - count_open_cells(maze)),
        }
        stats.update(gen_stats)
        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": [sr, sc],
            "end_point": [int(end[0]), int(end[1])],
            "generation_time": elapsed,
            "stats": stats,
            "error": None,
        }

    def remove_walls(self, maze_matrix: Any, wall_count: int) -> np.ndarray:
        """Randomly remove up to `wall_count` interior walls.

        Each removed wall must touch an open cell, and the final maze is verified
        to remain connected. The number of removed walls is stored in
        `last_removed_walls`. On invalid input, an unchanged copy is returned and
        the reason is stored in `last_error`.
        """
        self.last_error = None
        self.last_removed_walls = 0
        try:
            validation = self.validator.validate(maze_matrix, check_connectivity=False)
            if not validation["valid"]:
                raise ValueError(f"invalid maze matrix: {validation['message']}")
            if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
                raise TypeError("wall_count must be an integer")
            if wall_count < 0:
                raise ValueError("wall_count must be non-negative")
            maze = np.asarray(maze_matrix, dtype=np.uint8).copy()
            if count_components(maze) > 1:
                raise ValueError("maze is disconnected; wall removal skipped")
        except (TypeError, ValueError) as exc:
            self.last_error = str(exc)
            try:
                return np.asarray(maze_matrix, dtype=np.uint8).copy()
            except (TypeError, ValueError):
                return np.zeros((0, 0), dtype=np.uint8)

        rows, cols = maze.shape
        candidates = [
            (i, j)
            for i in range(1, rows - 1)
            for j in range(1, cols - 1)
            if maze[i, j] == WALL
        ]
        target = int(min(wall_count, len(candidates)))
        removed = 0
        if target > 0:
            order = self.rng.permutation(len(candidates))
            for k in order:
                if removed >= target:
                    break
                i, j = candidates[int(k)]
                maze[i, j] = PATH
                # Removing a wall keeps connectivity if the new cell touches open space.
                if open_neighbors(maze, (i, j)):
                    removed += 1
                else:
                    maze[i, j] = WALL

        if count_components(maze) > 1:
            self.last_error = "wall removal broke connectivity; returning original maze"
            return np.asarray(maze_matrix, dtype=np.uint8).copy()

        self.last_removed_walls = removed
        if removed < wall_count:
            self.last_error = (
                f"only {removed} of {wall_count} requested walls could be removed"
            )
        return maze
