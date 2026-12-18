"""High-level maze generation and post-processing (wall removal)."""

import random
import time

import numpy as np

from algorithms.common import (
    count_open_components,
    normalize_name,
    parse_size,
    to_matrix,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config

DEFAULT_STARTS = {"dfs": [0, 0], "prim": [1, 1]}
GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}


class MazeGenerator:
    """Facade for maze generation algorithms and wall removal.

    Attributes:
        rng: random number generator shared by all generators.
        config: Config instance providing default start points.
    """

    def __init__(self, seed=None, config=None):
        self.rng = random.Random(seed)
        self.config = config if config is not None else Config()

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze with the given algorithm ("dfs" or "prim").

        Returns a dict with keys: success, algorithm, maze_matrix, start_point,
        end_point, size, generation_time, error. On failure maze_matrix is None
        and error describes the problem.
        """
        name = normalize_name(algorithm)
        if name not in GENERATORS:
            return self._failure(algorithm, f"unsupported generation algorithm {algorithm!r}; "
                                            f"use 'dfs' or 'prim'")
        default_start = self.config.get(f"{name}_default_start", DEFAULT_STARTS[name])
        if start_point is None:
            start_point = default_start

        began = time.perf_counter()
        try:
            generator = GENERATORS[name](rng=self.rng)
            matrix, start, end = generator.generate(size, start_point)
            rows, cols = parse_size(size)
        except Exception as exc:  # report every problem instead of crashing
            return self._failure(name, str(exc))
        elapsed = time.perf_counter() - began

        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": matrix,
            "start_point": start,
            "end_point": end,
            "size": [rows, cols],
            "generation_time": float(elapsed),
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove walls that lie between two adjacent path cells.

        Removal count equals min(wall_count, available candidates). Each removal
        is verified not to disconnect the open cells.

        Returns:
            numpy.ndarray (uint8) optimized maze matrix.

        Raises:
            ValueError: for an invalid maze matrix or wall_count.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must not be negative")

        grid = to_matrix(maze_matrix).astype(np.uint8)
        result = grid.copy()
        rows, cols = result.shape

        candidates = []
        for row in range(rows):
            for col in range(cols):
                if result[row, col] != 1:
                    continue
                vertical = (0 < row < rows - 1
                            and result[row - 1, col] == 0 and result[row + 1, col] == 0)
                horizontal = (0 < col < cols - 1
                              and result[row, col - 1] == 0 and result[row, col + 1] == 0)
                if vertical or horizontal:
                    candidates.append((row, col))

        count = min(int(wall_count), len(candidates))
        chosen = self.rng.sample(candidates, count) if count > 0 else []
        for row, col in chosen:
            before = count_open_components(result)
            result[row, col] = 0
            if count_open_components(result) > before:
                # Connectivity would break: keep the wall.
                result[row, col] = 1
        return result

    @staticmethod
    def _failure(algorithm, message):
        return {
            "success": False,
            "algorithm": str(algorithm),
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "size": None,
            "generation_time": 0.0,
            "error": message,
        }
