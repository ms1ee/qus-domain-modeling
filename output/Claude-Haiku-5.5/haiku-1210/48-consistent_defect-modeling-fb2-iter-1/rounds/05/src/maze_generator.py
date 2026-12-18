"""Maze generation facade and wall-removal post-processing."""

import random

import numpy as np

from algorithms.common import count_components, to_point
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import DEFAULT_DFS_START, DEFAULT_PRIM_START, PATH_VALUE, SUPPORTED_GENERATORS, WALL_VALUE


def _error(message):
    return {
        "success": False,
        "error": message,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
    }


class MazeGenerator:
    """Entry point for maze generation algorithms and post-processing."""

    def __init__(self, seed=None):
        self.seed = seed
        self.rng = random.Random(seed)
        self.algorithm_name = None
        self.size = None
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze with "dfs" or "prim".

        Returns a dict with success, error, maze_matrix, start_point,
        end_point and generation_time. On failure, success is False and
        error describes the problem.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else ""
        if key not in SUPPORTED_GENERATORS:
            return _error(
                f"unsupported generation algorithm {algorithm!r}; "
                f"choose from {', '.join(SUPPORTED_GENERATORS)}"
            )
        if start_point is None:
            start_point = DEFAULT_DFS_START if key == "dfs" else DEFAULT_PRIM_START
        rng = random.Random(seed) if seed is not None else self.rng
        try:
            if key == "dfs":
                generator = DFSGenerator(rng)
            else:
                generator = PrimGenerator(rng)
            result = generator.generate(size, start_point)
        except (ValueError, TypeError) as exc:
            return _error(str(exc))
        result.update({"success": True, "error": None, "algorithm": key})
        self.algorithm_name = key
        self.size = result["maze_matrix"].shape
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Remove about wall_count walls lying between two adjacent path cells.

        Only interior walls are candidates, so the outer boundary is kept.
        Removal only opens passages, so connectivity is verified by comparing
        the number of connected path components before and after.
        Raises ValueError/TypeError with a descriptive message on bad input.
        """
        if not isinstance(maze_matrix, np.ndarray):
            raise TypeError("maze_matrix must be a numpy.ndarray")
        if maze_matrix.ndim != 2 or maze_matrix.size == 0:
            raise ValueError("maze_matrix must be a non-empty 2D matrix")
        if not np.isin(maze_matrix, (PATH_VALUE, WALL_VALUE)).all():
            raise ValueError("maze_matrix may only contain the values 0 and 1")
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        original = np.array(maze_matrix, copy=True)
        result = np.array(maze_matrix, copy=True)
        open_mask = result == PATH_VALUE
        before = count_components(open_mask)

        vertical = np.zeros(result.shape, dtype=bool)
        horizontal = np.zeros(result.shape, dtype=bool)
        vertical[1:-1, 1:-1] = open_mask[:-2, 1:-1] & open_mask[2:, 1:-1]
        horizontal[1:-1, 1:-1] = open_mask[1:-1, :-2] & open_mask[1:-1, 2:]
        candidates = (~open_mask) & (vertical | horizontal)
        coords = [(int(r), int(c)) for r, c in np.argwhere(candidates)]

        k = min(int(wall_count), len(coords))
        chosen = self.rng.sample(coords, k) if k > 0 else []
        for r, c in chosen:
            result[r, c] = PATH_VALUE

        after = count_components(result == PATH_VALUE)
        if after > before:
            self.last_removed_count = 0
            return original
        self.last_removed_count = len(chosen)
        return result
