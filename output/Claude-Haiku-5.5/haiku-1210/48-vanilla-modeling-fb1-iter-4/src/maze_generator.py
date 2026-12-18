"""Maze generation facade with wall removal post-processing.

Input `start_point` is given in cell coordinates ([row, col] over the cell grid,
default [0, 0]). Returned `start_point` / `end_point` are matrix coordinates
([row, col] in the returned maze_matrix), which are always path cells.
"""

import random
import time

import numpy as np

from algorithms._common import (
    check_maze_matrix,
    is_connected,
    to_coord,
    validate_cell,
    validate_dimensions,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator

GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}


def _normalize_size(size):
    """Accept an int (square) or a (rows, cols) pair and validate it."""
    if isinstance(size, (list, tuple, np.ndarray)):
        if len(size) != 2:
            raise ValueError(f"size must contain exactly 2 values, got {len(size)}")
        return validate_dimensions(size[0], size[1])
    return validate_dimensions(size, size)


class MazeGenerator:
    """Generates mazes with DFS or PRIM and removes walls on request."""

    def __init__(self, seed=None):
        self.seed = seed
        self.size = None
        self.start_point = None
        self.generation_time = None
        self.removed_count = 0
        self.last_removal_verified = False

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Returns a dict with keys: success, algorithm, maze_matrix, start_point,
        end_point, generation_time, size, error.
        """
        try:
            name = algorithm.strip().lower() if isinstance(algorithm, str) else None
            if name not in GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm {algorithm!r}; choose from dfs, prim"
                )
            rows, cols = _normalize_size(size)
            start_cell = to_coord(start_point if start_point is not None else [0, 0], "start_point")
            validate_cell(start_cell, rows, cols)
        except ValueError as exc:
            return self._error_result(str(exc))

        gen_seed = seed if seed is not None else self.seed
        generator = GENERATORS[name](seed=gen_seed)

        t0 = time.perf_counter()
        matrix = generator.generate(rows, cols, start_cell)
        elapsed = time.perf_counter() - t0

        end_cell = (rows - 1, cols - 1)
        if end_cell == start_cell:
            end_cell = (0, 0)

        start_matrix = [2 * start_cell[0] + 1, 2 * start_cell[1] + 1]
        end_matrix = [2 * end_cell[0] + 1, 2 * end_cell[1] + 1]

        self.size = (rows, cols)
        self.start_point = start_matrix
        self.generation_time = elapsed
        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": matrix,
            "start_point": start_matrix,
            "end_point": end_matrix,
            "generation_time": elapsed,
            "size": (rows, cols),
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Remove `wall_count` interior walls and return the new uint8 matrix.

        Walls that join two opposite path cells are preferred so that removals
        create real connections. Border walls are never removed. Raises
        ValueError on invalid input.
        """
        maze = check_maze_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        result = maze.astype(np.uint8, copy=True)
        h, w = result.shape
        primary = []
        fallback = []
        for r in range(1, h - 1):
            for c in range(1, w - 1):
                if result[r, c] != 1:
                    continue
                joins_vertical = result[r - 1, c] == 0 and result[r + 1, c] == 0
                joins_horizontal = result[r, c - 1] == 0 and result[r, c + 1] == 0
                if joins_vertical or joins_horizontal:
                    primary.append((r, c))
                else:
                    fallback.append((r, c))

        rng = random.Random(self.seed)
        requested = int(wall_count)
        chosen = rng.sample(primary, min(requested, len(primary)))
        remaining = requested - len(chosen)
        if remaining > 0:
            chosen += rng.sample(fallback, min(remaining, len(fallback)))

        for r, c in chosen:
            result[r, c] = 0

        self.removed_count = len(chosen)
        walls_before = int(np.count_nonzero(maze == 1))
        walls_after = int(np.count_nonzero(result == 1))
        if walls_before - walls_after != len(chosen):
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if is_connected(maze) and not is_connected(result):
            raise RuntimeError("wall removal verification failed: maze became disconnected")
        self.last_removal_verified = True
        return result

    @staticmethod
    def _error_result(message):
        return {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
            "error": message,
        }
