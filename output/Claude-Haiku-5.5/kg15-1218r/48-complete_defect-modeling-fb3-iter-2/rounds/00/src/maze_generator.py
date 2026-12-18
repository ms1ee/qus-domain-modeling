"""Maze generation facade with post-processing (wall removal)."""

import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from algorithms.search_utils import count_components, parse_point
from config import MIN_MAZE_SIZE
from maze_validator import MazeValidator


class MazeGenerator:
    """Generates mazes with DFS or Prim and removes walls on request.

    Maze convention: numpy.ndarray uint8, 0 = open path, 1 = wall.
    Coordinates are [row, column].
    The matrix has odd dimensions so that cells sit at odd indices; an even
    requested size is rounded up to the next odd number.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.size = None
        self.start_point = None
        self.memory = []
        self.last_error = None
        self.last_message = None
        self.last_removed_count = 0
        self._generators = {
            "dfs": DFSGenerator(self.rng),
            "prim": PrimGenerator(self.rng),
        }

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        algorithm: "dfs" or "prim".
        size: integer maze dimension (>= 3).
        start_point: [row, column] starting position, default [0, 0].
        Returns a dict with keys: success, error, algorithm, size, maze_matrix,
        start_point, end_point, generation_time, generation_statistics.
        """
        began = time.perf_counter()
        algo = algorithm.lower() if isinstance(algorithm, str) else None
        if algo not in self.SUPPORTED_ALGORITHMS:
            return self._failure(algorithm, f"Unsupported algorithm {algorithm!r}; "
                                 f"use one of {self.SUPPORTED_ALGORITHMS}", began)
        try:
            dim, start_cell, start_matrix, end_matrix = self._resolve_geometry(size, start_point)
        except (TypeError, ValueError) as exc:
            return self._failure(algo, str(exc), began)

        generator = self._generators[algo]
        try:
            matrix = np.array(generator.generate(dim, dim, start_cell), dtype=np.uint8)
        except Exception as exc:  # defensive: never crash the caller
            return self._failure(algo, f"Maze generation failed: {exc}", began)

        self.memory = list(generator.memory)
        self.size = dim
        self.start_point = start_matrix
        elapsed = time.perf_counter() - began
        return {
            "success": True,
            "error": None,
            "algorithm": algo,
            "size": dim,
            "maze_matrix": matrix,
            "start_point": start_matrix,
            "end_point": end_matrix,
            "generation_time": elapsed,
            "generation_statistics": {"generation_time": elapsed, "algorithm_name": algo},
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove up to wall_count interior walls.

        A wall is only removed if it touches at least one open cell, so no
        isolated region is created; the final connectivity is verified.
        Returns the optimized uint8 maze matrix. On invalid input, the error
        is stored in self.last_error and an empty array is returned.
        """
        self.last_error = None
        self.last_message = None
        self.last_removed_count = 0
        try:
            grid = self._coerce_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            self.last_error = str(exc)
            return np.zeros((0, 0), dtype=np.uint8)

        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            self.last_error = "wall_count must be an integer"
            return grid
        if wall_count < 0:
            self.last_error = f"wall_count must be non-negative, got {wall_count}"
            return grid

        original = grid.copy()
        rows, cols = grid.shape
        before_components = count_components(grid == 0)
        before_open = int(np.count_nonzero(grid == 0))

        candidates = [(r, c) for r in range(1, rows - 1) for c in range(1, cols - 1)
                      if grid[r, c] == 1]
        self.rng.shuffle(candidates)

        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            if not self._has_open_neighbor(grid, row, col):
                continue
            grid[row, col] = 0
            removed += 1

        after_components = count_components(grid == 0)
        after_open = int(np.count_nonzero(grid == 0))
        if after_components > before_components or after_open - before_open != removed:
            self.last_error = "Connectivity verification failed; walls were not removed"
            return original

        self.last_removed_count = removed
        if removed < wall_count:
            self.last_message = (f"Only {removed} of {wall_count} requested walls "
                                 f"could be removed safely")
        return grid

    @staticmethod
    def _has_open_neighbor(grid, row, col):
        """Return True if the cell at (row, col) touches an open cell."""
        for d_row, d_col in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            if grid[row + d_row, col + d_col] == 0:
                return True
        return False

    def _coerce_matrix(self, maze_matrix):
        """Validate and copy a maze matrix as uint8."""
        result = MazeValidator().validate(maze_matrix)
        if not result["valid"]:
            raise ValueError("; ".join(result["errors"]))
        return np.array(np.asarray(maze_matrix), dtype=np.uint8, copy=True)

    @staticmethod
    def _resolve_geometry(size, start_point):
        """Compute odd matrix dimension, snapped start cell and end point."""
        if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            raise TypeError(f"size must be an integer, got {type(size).__name__}")
        if size < MIN_MAZE_SIZE:
            raise ValueError(f"size must be at least {MIN_MAZE_SIZE}, got {size}")
        dim = int(size) if int(size) % 2 == 1 else int(size) + 1
        if start_point is None:
            start_point = [0, 0]
        row, col = parse_point(start_point, (dim, dim), "start")
        cells = (dim - 1) // 2
        cell_row = min(row // 2, cells - 1)
        cell_col = min(col // 2, cells - 1)
        start_matrix = [2 * cell_row + 1, 2 * cell_col + 1]
        end_matrix = [dim - 2, dim - 2]
        return dim, (cell_row, cell_col), start_matrix, end_matrix

    @staticmethod
    def _failure(algorithm, message, began):
        """Build a failure result dictionary."""
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": time.perf_counter() - began,
            "generation_statistics": None,
        }
