"""Maze generation facade with wall removal post-processing."""

import random
import time

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    OPEN,
    WALL,
    count_components,
    ensure_maze_array,
    in_bounds,
    normalize_point,
    normalize_size,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config

SUPPORTED_GENERATORS = ("dfs", "prim")
_ALIASES = {"dfs": "dfs", "prim": "prim"}


def normalize_generator_name(name):
    """Return the canonical generator name, or None when unsupported."""
    if not isinstance(name, str):
        return None
    return _ALIASES.get(name.strip().lower())


class MazeGenerator:
    """Generates mazes with DFS or Prim and removes walls on request."""

    def __init__(self, config=None, seed=None):
        self.config = config if config is not None else Config()
        if seed is None:
            seed = self.config.get("random_seed")
        self._rng = random.Random(seed)
        self.algorithm_name = None
        self.size = None
        self.start_point_default = [0, 0]
        self.last_removed_count = 0
        self.last_error = None

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, columns); both must be at least 1.
            start_point: optional [row, column]; defaults to [0, 0].

        Returns:
            dict with success, error, error_message, algorithm, size,
            maze_matrix (uint8 numpy array of 0 = open and 1 = wall),
            start_point, end_point ([row, column] lists) and
            generation_time (seconds).
        """
        key = normalize_generator_name(algorithm)
        if key is None:
            return self._failure(
                algorithm,
                f"unsupported generation algorithm '{algorithm}', expected 'dfs' or 'prim'",
            )
        try:
            rows, cols = normalize_size(size)
            start = list(self.start_point_default) if start_point is None else list(
                normalize_point(start_point, "start point")
            )
            if not in_bounds((rows, cols), start):
                raise ValueError(
                    f"start point {start} is out of bounds for maze of size ({rows}, {cols})"
                )
        except (TypeError, ValueError) as exc:
            return self._failure(key, str(exc))

        try:
            generator = self._create_generator(key)
            began = time.perf_counter()
            maze, start_out, end_out = generator.generate(rows, cols, tuple(start))
            elapsed = time.perf_counter() - began
        except Exception as exc:  # noqa: BLE001
            return self._failure(key, f"maze generation failed: {exc}")

        self.algorithm_name = key
        self.size = (rows, cols)
        return {
            "success": True,
            "error": None,
            "error_message": None,
            "algorithm": key,
            "size": (rows, cols),
            "maze_matrix": maze,
            "start_point": start_out,
            "end_point": end_out,
            "generation_time": float(elapsed),
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly open walls while keeping the maze connected.

        A wall is opened only if it touches at least one open cell, which
        guarantees that the number of connected regions never increases.
        Walls on the border are eligible as well.

        Args:
            maze_matrix: original 2D maze matrix (0 = open, 1 = wall).
            wall_count: number of walls to try to remove (non-negative int).

        Returns:
            numpy.ndarray: optimized uint8 maze matrix, or None when the
            inputs are invalid (the reason is stored in self.last_error).
        """
        self.last_error = None
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            self.last_error = "wall_count must be an integer"
            return None
        if wall_count < 0:
            self.last_error = "wall_count cannot be negative"
            return None
        try:
            maze = ensure_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            self.last_error = str(exc)
            return None

        rows, cols = maze.shape
        result = maze.copy()

        before_walls = int(np.count_nonzero(result == WALL))
        candidates = [
            (row, col)
            for row in range(rows)
            for col in range(cols)
            if result[row, col] == WALL
        ]
        self._rng.shuffle(candidates)

        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            if self._has_open_neighbor(result, row, col):
                result[row, col] = OPEN
                removed += 1

        after_walls = int(np.count_nonzero(result == WALL))
        if before_walls - after_walls != removed:
            self.last_error = "wall removal verification failed: wall count mismatch"
            return None
        if count_components(result.tolist()) > count_components(maze.tolist()):
            self.last_error = "wall removal verification failed: maze connectivity broken"
            return None

        self.last_removed_count = removed
        return result

    def _create_generator(self, key):
        if key == "dfs":
            return DFSGenerator(rng=self._rng)
        return PrimGenerator(rng=self._rng)

    @staticmethod
    def _has_open_neighbor(matrix, row, col):
        rows, cols = matrix.shape
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and matrix[n_row, n_col] == OPEN:
                return True
        return False

    @staticmethod
    def _failure(algorithm, message):
        return {
            "success": False,
            "error": message,
            "error_message": message,
            "algorithm": algorithm,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
