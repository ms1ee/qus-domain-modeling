"""Maze generation facade with wall-removal post-processing."""

import time

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import (
    DEFAULT_START_POINT,
    GENERATION_ALGORITHMS,
    MAX_MAZE_DIMENSION,
    MIN_MAZE_DIMENSION,
    PATH,
    WALL,
    normalize_algorithm_name,
)
from maze_validator import count_components, normalize_maze, to_point


def _normalize_size(size):
    """Return (height, width) as odd integers.

    Raises:
        TypeError: For non-integer dimensions.
        ValueError: For negative, zero or too small/large dimensions.
    """
    if isinstance(size, (list, tuple, np.ndarray)):
        if len(size) != 2:
            raise ValueError(f"size must have exactly two dimensions [height, width], got {len(size)}")
        dims = list(size)
    else:
        dims = [size, size]

    checked = []
    for value in dims:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"maze size must be integer, got {value!r}")
        value = int(value)
        if value < MIN_MAZE_DIMENSION:
            raise ValueError(
                f"maze dimension must be at least {MIN_MAZE_DIMENSION}, got {value} "
                "(negative, zero or too small sizes are not allowed)"
            )
        if value > MAX_MAZE_DIMENSION:
            raise ValueError(f"maze dimension must not exceed {MAX_MAZE_DIMENSION}, got {value}")
        if value % 2 == 0:
            value += 1  # cell-based mazes need odd dimensions
        checked.append(value)
    return checked[0], checked[1]


class MazeGenerator:
    """Generates perfect mazes with DFS or Prim and post-processes them."""

    def __init__(self, seed=None):
        """Create a generator.

        Args:
            seed: Optional integer seed for reproducible mazes.
        """
        self._rng = np.random.default_rng(seed)
        self.last_removal_report = {}

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or [height, width]. Even dimensions are increased by 1.
            start_point: [row, column] start; defaults to [0, 0]. Odd coordinates
                are snapped down to the enclosing cell.

        Returns:
            dict with keys success, error, algorithm, maze_matrix (uint8 ndarray),
            start_point, end_point, size, generation_time and statistics.
            On invalid input success is False and error describes the problem.
        """
        began = time.perf_counter()
        key = normalize_algorithm_name(algorithm)
        try:
            if key not in GENERATION_ALGORITHMS:
                raise ValueError(f"unsupported generation algorithm {algorithm!r}; choose 'dfs' or 'prim'")
            height, width = _normalize_size(size)
            raw_start = DEFAULT_START_POINT if start_point is None else start_point
            row, col = to_point(raw_start, "start_point")
            if not (0 <= row < height and 0 <= col < width):
                raise ValueError(
                    f"start_point [{row}, {col}] is out of bounds for a maze of size {height}x{width}"
                )
        except (TypeError, ValueError) as exc:
            return self._error_result(str(exc))

        start = (row - row % 2, col - col % 2)
        if key == "dfs":
            maze = generate_dfs_maze(height, width, start, self._rng)
        else:
            maze = generate_prim_maze(height, width, start, self._rng)
        elapsed = time.perf_counter() - began

        open_count = int(np.count_nonzero(maze == PATH))
        return {
            "success": True,
            "error": None,
            "algorithm": key,
            "maze_matrix": maze,
            "start_point": [start[0], start[1]],
            "end_point": [height - 1, width - 1],
            "size": [height, width],
            "generation_time": elapsed,
            "statistics": {
                "generation_time": elapsed,
                "open_cells": open_count,
                "wall_cells": int(maze.size - open_count),
                "start_snapped": start != (row, col),
            },
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove walls while preserving connectivity.

        Only walls adjacent to an open cell are candidates, so removing them
        never creates isolated regions. Connectivity is verified afterwards.

        Args:
            maze_matrix: Original maze matrix.
            wall_count: Number of walls to remove (non-negative integer).

        Returns:
            numpy.ndarray (uint8) optimized maze. Details are stored in
            self.last_removal_report (requested, removed, connectivity_preserved, ...).

        Raises:
            TypeError: If maze_matrix or wall_count has the wrong type.
            ValueError: If maze_matrix is invalid or wall_count is negative.
        """
        maze = normalize_maze(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        regions_before = count_components(maze)
        height, width = maze.shape
        grid = maze.tolist()
        candidates = []
        for row in range(height):
            for col in range(width):
                if grid[row][col] != WALL:
                    continue
                for d_row, d_col in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    n_row, n_col = row + d_row, col + d_col
                    if 0 <= n_row < height and 0 <= n_col < width and grid[n_row][n_col] == PATH:
                        candidates.append((row, col))
                        break

        result = maze.copy()
        requested = int(wall_count)
        chosen_count = min(requested, len(candidates))
        if chosen_count > 0:
            chosen = self._rng.choice(len(candidates), size=chosen_count, replace=False)
            for idx in chosen:
                row, col = candidates[int(idx)]
                result[row, col] = PATH

        walls_before = int(np.count_nonzero(maze == WALL))
        walls_after = int(np.count_nonzero(result == WALL))
        removed = walls_before - walls_after
        regions_after = count_components(result)
        connectivity_preserved = regions_after <= regions_before
        if not connectivity_preserved:
            result = maze.copy()
            removed = 0
            regions_after = regions_before

        self.last_removal_report = {
            "requested": requested,
            "removed": int(removed),
            "candidate_walls": len(candidates),
            "walls_removed_verified": removed == chosen_count if connectivity_preserved else False,
            "connectivity_preserved": bool(connectivity_preserved),
            "regions_before": int(regions_before),
            "regions_after": int(regions_after),
        }
        return result

    @staticmethod
    def _error_result(message):
        return {
            "success": False,
            "error": message,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "size": None,
            "generation_time": 0.0,
            "statistics": {},
        }
