"""Maze generation facade and wall-removal post-processing."""

import numbers
import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_validator import MazeValidator
from utils.grid import (
    DIRECTIONS,
    bfs_distances,
    count_components,
    normalize_size,
    open_list,
    to_point,
)


class MazeGenerator:
    """Generates mazes with DFS or Prim and removes walls for variety."""

    SUPPORTED_ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed=None):
        self.seed = seed
        self.rng = random.Random(seed)
        self.algorithm_name = None
        self.size = None
        self.start_point = None
        self.last_removed_count = 0
        self.last_connectivity_ok = None

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Returns a dict with keys: success, error, maze_matrix, start_point,
        end_point, generation_time, algorithm, size.
        The start point is snapped down to the nearest cell position (even row/column).
        """
        began = time.perf_counter()
        name = algorithm.strip().lower() if isinstance(algorithm, str) else ""
        if name not in self.SUPPORTED_ALGORITHMS:
            return self._error(
                f"unsupported generation algorithm: {algorithm!r}; expected 'dfs' or 'prim'"
            )
        try:
            rows, cols = normalize_size(size)
        except ValueError as exc:
            return self._error(str(exc))
        if start_point is None:
            start_point = [0, 0]
        try:
            start_row, start_col = to_point(start_point, (rows, cols), "start_point")
        except ValueError as exc:
            return self._error(str(exc))

        snapped = [start_row - start_row % 2, start_col - start_col % 2]
        if name == "dfs":
            generator = DFSGenerator(self.rng)
        else:
            generator = PrimGenerator(self.rng)
        maze = generator.generate(rows, cols, snapped)
        end_point = self._farthest_point(maze, snapped)
        elapsed = time.perf_counter() - began

        self.algorithm_name = name
        self.size = (rows, cols)
        self.start_point = snapped
        return {
            "success": True,
            "error": None,
            "maze_matrix": maze,
            "start_point": snapped,
            "end_point": end_point,
            "generation_time": elapsed,
            "algorithm": name,
            "size": (rows, cols),
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Remove up to wall_count interior walls and return a new uint8 maze.

        Only walls adjacent to an open cell are removed, so connectivity is preserved.
        The input matrix is not modified.
        """
        if not isinstance(maze_matrix, np.ndarray):
            raise ValueError("maze matrix must be a numpy.ndarray")
        errors = MazeValidator().check_structure(maze_matrix)
        if errors:
            raise ValueError("invalid maze matrix: " + "; ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, numbers.Integral) or wall_count < 0:
            raise ValueError("wall_count must be a non-negative integer")

        original = np.array(maze_matrix, dtype=np.uint8, copy=True)
        self.last_removed_count = 0
        self.last_connectivity_ok = None
        if wall_count == 0:
            self.last_connectivity_ok = count_components(open_list(original)) <= 1
            return original.copy()

        maze = original.copy()
        rows, cols = maze.shape
        original_components = count_components(open_list(maze))

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if maze[row, col] == 1 and any(
                    maze[row + d_row, col + d_col] == 0 for d_row, d_col in DIRECTIONS
                ):
                    candidates.append((row, col))
        self.rng.shuffle(candidates)

        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            maze[row, col] = 0
            removed += 1

        components = count_components(open_list(maze))
        if components > original_components:
            # Safety net: never return a maze that became more fragmented.
            maze = original.copy()
            removed = 0
            components = original_components

        self.last_removed_count = removed
        self.last_connectivity_ok = components <= max(original_components, 1)
        return maze

    @staticmethod
    def _farthest_point(maze, start):
        distances = bfs_distances(open_list(maze), tuple(start))
        best = max(distances.items(), key=lambda item: (item[1], item[0]))
        return [int(best[0][0]), int(best[0][1])]

    def _error(self, message):
        return {
            "success": False,
            "error": message,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "size": None,
        }
