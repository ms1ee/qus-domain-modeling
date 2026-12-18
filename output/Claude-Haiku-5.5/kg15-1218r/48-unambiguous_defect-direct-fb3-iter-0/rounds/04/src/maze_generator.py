"""Maze generation facade and wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms import dfs_generator, prim_generator
from algorithms.common import PATH, WALL, bfs_distances, check_maze, label_components, parse_point
from config import DEFAULT_CONFIG


class MazeGenerator:
    """Generate perfect mazes with DFS or PRIM and post-process them.

    `size` is the number of cells per dimension (an int for a square maze or
    a (rows, cols) pair). The returned maze matrix has shape
    (2*rows-1, 2*cols-1); cells are at even-even positions.
    """

    GENERATORS = {
        "dfs": dfs_generator.generate,
        "prim": prim_generator.generate,
    }

    def __init__(self):
        self.last_walls_removed = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Parameters:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) number of cells.
            start_point: [row, col] matrix coordinate, both even; default [0, 0].
            seed: optional random seed for reproducibility.

        Returns:
            dict with success, maze_matrix (uint8 ndarray), start_point,
            end_point, generation_time, statistics and message. On failure
            success is False and maze_matrix is None.
        """
        if not isinstance(algorithm, str) or algorithm.strip().lower() not in self.GENERATORS:
            return self._error(
                f"Unsupported generation algorithm {algorithm!r}; "
                f"choose from {sorted(self.GENERATORS)}"
            )
        key = algorithm.strip().lower()

        ok, msg, dims = self._parse_size(size)
        if not ok:
            return self._error(msg)
        rows, cols = dims

        if start_point is None:
            start_point = list(DEFAULT_CONFIG["default_start_point"])
        shape = (2 * rows - 1, 2 * cols - 1)
        ok, msg, start = parse_point(start_point, shape, "start_point")
        if not ok:
            return self._error(msg)
        if start[0] % 2 or start[1] % 2:
            return self._error(
                "start_point must be a cell coordinate with both row and column even "
                "(for example [0, 0] or [2, 4])"
            )
        start_cell = (start[0] // 2, start[1] // 2)

        rng = random.Random(seed)
        began = time.perf_counter()
        try:
            raw = self.GENERATORS[key](rows, cols, start_cell, rng)
        except Exception as exc:  # defensive: never crash the caller
            return self._error(f"generation failed: {exc}")
        elapsed = time.perf_counter() - began

        maze = raw["maze_matrix"].astype(np.uint8)
        end = self._farthest_cell(maze, start)
        statistics = {
            "algorithm": key,
            "rows": rows,
            "cols": cols,
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "cells": rows * cols,
            "open_cells": int(np.count_nonzero(maze == PATH)),
            "memory_steps": len(raw["memory"]),
            "generation_time": elapsed,
        }
        return {
            "success": True,
            "maze_matrix": maze,
            "start_point": [int(start[0]), int(start[1])],
            "end_point": end,
            "generation_time": elapsed,
            "statistics": statistics,
            "message": f"Maze generated with {key} in {elapsed:.6f} s",
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove a number of random walls while keeping the maze connected.

        Only walls lying between two cells (mixed-parity positions with at
        least two open neighbours) are candidates. Each removal is verified
        to not increase the number of disconnected regions; removals that
        would do so are reverted.

        Parameters:
            maze_matrix: original maze matrix.
            wall_count: number of walls to try to remove (non-negative int).
            seed: optional random seed.

        Returns:
            optimized maze matrix (uint8 ndarray). The number of walls removed
            is stored in self.last_walls_removed.

        Raises:
            ValueError: for invalid maze matrices or wall_count values.
        """
        ok, msg, grid = check_maze(maze_matrix)
        if not ok:
            raise ValueError(msg)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)) or wall_count < 0:
            raise ValueError("wall_count must be a non-negative integer")

        result = grid.copy()
        rows, cols = result.shape
        candidates = []
        for i in range(rows):
            for j in range(cols):
                if (i + j) % 2 == 1 and result[i, j] == WALL:
                    open_count = 0
                    for di, dj in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        ni, nj = i + di, j + dj
                        if 0 <= ni < rows and 0 <= nj < cols and result[ni, nj] == PATH:
                            open_count += 1
                    if open_count >= 2:
                        candidates.append((i, j))

        self.last_walls_removed = 0
        if wall_count == 0 or not candidates:
            return result

        rng = random.Random(seed)
        chosen = rng.sample(candidates, min(int(wall_count), len(candidates)))
        _, regions_before = label_components(result)
        removed = 0
        for i, j in chosen:
            result[i, j] = PATH
            _, regions_now = label_components(result)
            if regions_now > regions_before:
                result[i, j] = WALL  # verification failed: revert
                continue
            removed += 1
        self.last_walls_removed = removed
        return result

    @staticmethod
    def _parse_size(size):
        limit = DEFAULT_CONFIG["max_cells_per_side"]
        if isinstance(size, (list, tuple, np.ndarray)):
            values = list(size)
            if len(values) != 2:
                return False, "size must be an int or a pair (rows, cols)", None
        else:
            values = [size, size]
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                return False, f"size values must be integers, got {value!r}", None
            if value <= 0:
                return False, f"size must be positive, got {value}", None
            if value > limit:
                return False, f"size {value} exceeds max_cells_per_side={limit}", None
        return True, "", (int(values[0]), int(values[1]))

    @staticmethod
    def _farthest_cell(maze, start):
        dist = bfs_distances(maze, start)
        cells = dist[::2, ::2]
        best = cells.max()
        idx = np.argwhere(cells == best)[-1]
        return [int(idx[0]) * 2, int(idx[1]) * 2]

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "statistics": {},
            "message": message,
        }
