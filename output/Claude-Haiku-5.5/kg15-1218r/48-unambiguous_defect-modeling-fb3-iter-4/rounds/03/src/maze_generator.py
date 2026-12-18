"""Maze generation facade and wall removal post-processing."""

import random

import numpy as np

from algorithms.common import OPEN, WALL
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_validator import check_structure, count_components

GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}
NEIGHBOR_STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class WallRemover:
    """Randomly removes interior walls to create loops in a maze."""

    def __init__(self, wall_count, rng=None):
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must not be negative")
        self.wall_count = int(wall_count)
        self.rng = rng if rng is not None else random.Random()
        self.removed_count = 0

    def remove(self, maze_matrix):
        """Return a copy of the maze with up to wall_count walls removed.

        Only walls that separate at least two open cells are removed, so the
        number of connected regions never increases. The removal is verified
        by counting walls before and after and by re-checking connectivity.
        """
        arr, errors = check_structure(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))
        original = arr.copy()
        self.removed_count = 0
        if self.wall_count == 0:
            return original

        rows, cols = original.shape
        original_regions = count_components(original)
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if original[r, c] != WALL:
                    continue
                open_neighbors = sum(
                    1 for d_r, d_c in NEIGHBOR_STEPS if original[r + d_r, c + d_c] == OPEN
                )
                if open_neighbors >= 2:
                    candidates.append((r, c))
        self.rng.shuffle(candidates)

        walls_before = int(np.count_nonzero(original == WALL))
        maze = original.copy()
        for r, c in candidates[: self.wall_count]:
            maze[r, c] = OPEN

        if count_components(maze) > original_regions:
            # Safety net: never return a maze with more disconnected regions.
            return original

        walls_after = int(np.count_nonzero(maze == WALL))
        self.removed_count = walls_before - walls_after
        return maze


class MazeGenerator:
    """Generates mazes with DFS or PRIM and removes walls on request."""

    ALGORITHMS = tuple(GENERATORS)

    def __init__(self, seed=None):
        self.seed = seed
        self._rng = random.Random(seed)
        self.last_generation_time = 0.0
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        algorithm   : "dfs" or "prim"
        size        : int or (rows, cols); even values are reduced to odd
        start_point : [row, col] starting position (default [0, 0])
        seed        : optional random seed for reproducible output

        Returns a dict with keys: success, error, algorithm, maze_matrix,
        start_point, end_point, generation_time. On failure maze_matrix is None.
        """
        name = str(algorithm).strip().lower() if algorithm is not None else ""
        if name not in GENERATORS:
            return self._error(
                f"unknown algorithm '{algorithm}'; choose from {', '.join(self.ALGORITHMS)}",
                name or None,
            )
        rng = random.Random(seed) if seed is not None else self._rng
        try:
            generator = GENERATORS[name](size, start_point, rng=rng)
            output = generator.generate()
        except (TypeError, ValueError) as exc:
            return self._error(str(exc), name)

        self.last_generation_time = output["generation_time"]
        output.update({"success": True, "error": None, "algorithm": name})
        return output

    def remove_walls(self, maze_matrix, wall_count):
        """Return a maze copy with up to wall_count walls removed.

        Raises ValueError with a descriptive message for invalid input.
        """
        remover = WallRemover(wall_count, rng=self._rng)
        result = remover.remove(maze_matrix)
        self.last_removed_count = remover.removed_count
        return result

    @staticmethod
    def _error(message, algorithm):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
