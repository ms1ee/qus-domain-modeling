"""Maze generation and post-processing facade.

Provides DFS and PRIM generation with custom start points, end point
selection, and random wall removal with connectivity verification.
"""

import random
import time

import numpy as np

from algorithms._common import cell_indices, default_endpoints
from algorithms.dfs_generator import generate_dfs
from algorithms.prim_generator import generate_prim
from config import MIN_MAZE_SIZE, PATH, WALL
from maze_validator import bfs_distances, count_open_regions, parse_point, to_maze_array

GENERATORS = {"dfs": generate_dfs, "prim": generate_prim}


def _check_dimension(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"maze {name} must be an integer, got {value!r}")
    value = int(value)
    if value < 0:
        raise ValueError(f"negative maze size is not allowed: {name}={value}")
    if value < MIN_MAZE_SIZE:
        raise ValueError(f"maze {name} must be at least {MIN_MAZE_SIZE}, got {value}")
    return value


def _resolve_size(size):
    """Turn an int or (rows, cols) pair into validated dimensions."""
    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            raise ValueError("size tuple must contain exactly two values (rows, cols)")
        rows, cols = size
    else:
        rows = cols = size
    return _check_dimension(rows, "rows"), _check_dimension(cols, "cols")


def _nearest_cell_index(cells, value):
    """Index of the cell-centre coordinate closest to value."""
    return min(range(len(cells)), key=lambda i: (abs(cells[i] - value), i))


class MazeGenerator:
    """Generates and post-processes mazes."""

    def __init__(self, seed=None):
        """Create a generator; seed makes results reproducible."""
        self._rng = random.Random(seed)

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or (rows, cols) maze dimensions (matrix shape).
            start_point: [row, column] start coordinate, default [0, 0]. It is
                snapped to the nearest passage cell; the snapped value is returned.

        Returns:
            dict: success, algorithm, maze_matrix (uint8 0/1 ndarray), start_point,
            end_point (farthest reachable cell from start), generation_time,
            statistics, error.
        """
        algo = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if algo not in GENERATORS:
            return self._failure(algo, f"unknown maze generation algorithm {algorithm!r}; expected 'dfs' or 'prim'")
        try:
            rows, cols = _resolve_size(size)
            raw_start = [0, 0] if start_point is None else start_point
            sr, sc = parse_point(raw_start, "start_point")
            if not (0 <= sr < rows and 0 <= sc < cols):
                raise ValueError(f"start_point {[sr, sc]} is out of bounds for maze size {rows}x{cols}")

            cells_r = cell_indices(rows)
            cells_c = cell_indices(cols)
            ci = _nearest_cell_index(cells_r, sr)
            cj = _nearest_cell_index(cells_c, sc)
            snapped_start = [cells_r[ci], cells_c[cj]]

            began = time.perf_counter()
            result = GENERATORS[algo](rows, cols, (ci, cj), self._rng)
            elapsed = time.perf_counter() - began
        except ValueError as exc:
            return self._failure(algo, str(exc))

        maze = result["maze_matrix"]
        end_node = self._farthest_cell(maze, tuple(snapped_start))
        open_cells = int(np.count_nonzero(maze == PATH))
        return {
            "success": True,
            "algorithm": algo,
            "maze_matrix": maze,
            "start_point": snapped_start,
            "end_point": [end_node[0], end_node[1]],
            "generation_time": elapsed,
            "statistics": {
                "generation_time": elapsed,
                "shape": [rows, cols],
                "open_cells": open_cells,
                "wall_cells": int(maze.size - open_cells),
                "cells": len(cells_r) * len(cells_c),
            },
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls and verify connectivity.

        Args:
            maze_matrix: Original maze matrix.
            wall_count: Maximum number of walls to remove (capped by available interior walls).

        Returns:
            numpy.ndarray: Optimized uint8 maze with at least the requested walls removed
            (when available). Border walls are never removed.

        Raises:
            ValueError: On invalid maze or wall_count.
        """
        maze = to_maze_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = maze.shape
        regions_before = count_open_regions(maze)
        walls_before = int(np.count_nonzero(maze == WALL))
        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if maze[r, c] == WALL
        ]
        count = min(int(wall_count), len(candidates))
        chosen = self._rng.sample(candidates, count)

        result = maze.copy()
        for r, c in chosen:
            result[r, c] = PATH

        removed = walls_before - int(np.count_nonzero(result == WALL))
        if removed != count:
            raise RuntimeError(f"wall removal mismatch: expected {count} removals, got {removed}")
        if count_open_regions(result) > regions_before:
            raise RuntimeError("wall removal broke maze connectivity")
        return result

    @staticmethod
    def _farthest_cell(maze, start):
        dist = bfs_distances(maze, start)
        return max(dist, key=lambda node: dist[node])

    @staticmethod
    def _failure(algorithm, message):
        return {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "statistics": {},
            "error": message,
        }
