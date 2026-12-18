"""Maze generation facade and wall-removal post-processing."""

import random

import numpy as np

from algorithms.common import check_maze_matrix
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config
from maze_validator import count_open_regions


class MazeGenerator:
    """Entry point for generating mazes and post-processing them."""

    GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, config=None):
        self.config = config if config is not None else Config()
        self.size = None
        self.start_point = None
        self.generation_time = 0.0
        self.removed_walls = 0
        self.last_error = None

    @staticmethod
    def _failure(error):
        return {
            "success": False,
            "error": error,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        algorithm: "dfs" or "prim". size: matrix dimension (>= 3).
        start_point: [row, column], defaults to the configured start point.
        Returns a dict with success, error, algorithm, maze_matrix (uint8),
        start_point, end_point and generation_time.
        """
        key = algorithm.strip().lower() if isinstance(algorithm, str) else ""
        if key not in self.GENERATORS:
            return self._failure(
                f"unsupported generation algorithm {algorithm!r}; "
                f"choose from {sorted(self.GENERATORS)}"
            )
        if start_point is None:
            start_point = self.config.default_start_point

        generator = self.GENERATORS[key]()
        try:
            result = generator.generate(size, start_point, seed)
        except ValueError as exc:
            self.last_error = str(exc)
            return self._failure(str(exc))
        except Exception as exc:  # defensive: never crash the caller
            self.last_error = f"maze generation failed: {exc}"
            return self._failure(self.last_error)

        maze = result["maze_matrix"]
        self.size = int(maze.shape[0])
        self.start_point = list(result["start_point"])
        self.generation_time = result["generation_time"]
        self.last_error = None
        return {
            "success": True,
            "error": None,
            "algorithm": key,
            "maze_matrix": maze,
            "start_point": list(result["start_point"]),
            "end_point": list(result["end_point"]),
            "generation_time": result["generation_time"],
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove up to wall_count interior walls.

        Only walls separating two open cells are removed, so the maze stays
        connected. Returns a new uint8 matrix. On invalid input, the error is
        stored in last_error and an unchanged copy is returned.
        """
        self.last_error = None
        self.removed_walls = 0
        error = check_maze_matrix(maze_matrix)
        if error is not None:
            self.last_error = error
            if isinstance(maze_matrix, np.ndarray):
                return maze_matrix.copy()
            return np.zeros((0, 0), dtype=np.uint8)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            self.last_error = f"wall_count must be an integer, got {wall_count!r}"
            return maze_matrix.copy()
        if wall_count < 0:
            self.last_error = f"wall_count must be non-negative, got {wall_count}"
            return maze_matrix.copy()
        if not np.isin(maze_matrix, [0, 1]).all():
            self.last_error = "maze_matrix must contain only 0 and 1 values"
            return maze_matrix.copy()

        original = maze_matrix.astype(np.uint8, copy=True)
        work = original.copy()
        open_mask = work == 0
        regions_before = count_open_regions(open_mask)

        rows, cols = work.shape
        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if work[row, col] != 1:
                    continue
                vertical = open_mask[row - 1, col] and open_mask[row + 1, col]
                horizontal = open_mask[row, col - 1] and open_mask[row, col + 1]
                if vertical or horizontal:
                    candidates.append((row, col))

        rng = random.Random(seed)
        rng.shuffle(candidates)
        selected = candidates[:int(wall_count)]
        if int(wall_count) > len(candidates):
            self.last_error = (
                f"only {len(candidates)} removable walls available; "
                f"requested {int(wall_count)}"
            )
        for row, col in selected:
            work[row, col] = 0

        # Verify connectivity after removal
        regions_after = count_open_regions(work == 0)
        if regions_after > regions_before:
            self.last_error = "wall removal would disconnect the maze; no walls removed"
            return original

        self.removed_walls = int(np.count_nonzero((original == 1) & (work == 0)))
        return work
