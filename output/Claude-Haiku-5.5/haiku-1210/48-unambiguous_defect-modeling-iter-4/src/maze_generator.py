"""Maze generation facade plus wall-removal post-processing."""

import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import (
    DEFAULT_START_POINT,
    MAX_MAZE_SIZE,
    MIN_MAZE_SIZE,
    OPEN,
    SUPPORTED_GENERATORS,
    WALL,
)
from grid_utils import check_matrix, count_components, neighbors, parse_point
from maze_validator import MazeValidator


class MazeGenerator:
    """Creates mazes with DFS or Prim and removes walls for extra loops."""

    def __init__(self, seed=None):
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.size = None
        self.start_point = None
        self.algorithm_name = None
        self.last_error = None
        self.walls_removed = 0

    def generate(self, algorithm, size, start_point=None) -> dict:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: matrix dimension; values below 3 are rejected, even values are
                increased by one so the lattice is complete.
            start_point: [row, col] inside the maze; snapped down to an even
                coordinate so it lies on the cell lattice. Defaults to [0, 0].

        Returns:
            dict with keys: success, error, maze_matrix (uint8, 0/1),
            start_point, end_point, generation_time, algorithm, size.
        """
        if not isinstance(algorithm, str):
            return self._failure("algorithm must be a string")
        name = algorithm.strip().lower()
        if name not in SUPPORTED_GENERATORS:
            return self._failure(
                f"unsupported algorithm '{algorithm}'; choose from {list(SUPPORTED_GENERATORS)}",
                algorithm=algorithm,
            )
        if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
            return self._failure("size must be an integer", algorithm=name)
        size = int(size)
        if size < MIN_MAZE_SIZE:
            return self._failure(f"size must be at least {MIN_MAZE_SIZE}, got {size}", algorithm=name)
        if size > MAX_MAZE_SIZE:
            return self._failure(f"size must be at most {MAX_MAZE_SIZE}, got {size}", algorithm=name)
        if size % 2 == 0:
            size += 1

        raw_start = DEFAULT_START_POINT if start_point is None else start_point
        start, err = parse_point(raw_start, (size, size), "start_point")
        if err is not None:
            return self._failure(err, algorithm=name, size=size)
        start = (start[0] - start[0] % 2, start[1] - start[1] % 2)
        end = (size - 1, size - 1)
        if end == start:
            end = (0, 0)

        generator = DFSGenerator() if name == "dfs" else PrimGenerator()
        t0 = time.perf_counter()
        matrix = generator.generate(size, start, rng=self.rng)
        elapsed = time.perf_counter() - t0

        check = MazeValidator().validate(matrix, list(start), list(end))
        if not check["valid"]:
            return self._failure(
                "generated maze failed validation: " + "; ".join(check["errors"]),
                algorithm=name, size=size,
            )

        self.size = size
        self.start_point = [int(start[0]), int(start[1])]
        self.algorithm_name = name
        self.last_error = None
        return {
            "success": True,
            "error": None,
            "maze_matrix": matrix,
            "start_point": [int(start[0]), int(start[1])],
            "end_point": [int(end[0]), int(end[1])],
            "generation_time": float(elapsed),
            "algorithm": name,
            "size": size,
        }

    def remove_walls(self, maze_matrix, wall_count) -> np.ndarray:
        """Randomly remove up to ``wall_count`` interior walls.

        Only interior walls with at least two open orthogonal neighbours are
        candidates, so the outer border stays intact and new loops appear.
        Connectivity is verified afterwards; on failure the original maze is
        returned. The number of removed walls is stored in ``walls_removed``.

        Returns:
            numpy.ndarray (uint8, 0/1) of the optimized maze.
        """
        self.walls_removed = 0
        err = check_matrix(maze_matrix)
        if err is not None:
            self.last_error = err
            return np.zeros((0, 0), dtype=np.uint8)
        original = self._normalize(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)) or wall_count < 0:
            self.last_error = "wall_count must be a non-negative integer"
            return original

        grid = original.copy()
        rows, cols = grid.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if grid[r, c] == WALL and sum(1 for _ in neighbors(grid, r, c)) >= 2:
                    candidates.append((r, c))

        if candidates and wall_count > 0:
            order = self.rng.permutation(len(candidates))
            chosen = order[: min(int(wall_count), len(candidates))]
            for idx in chosen:
                r, c = candidates[int(idx)]
                grid[r, c] = OPEN

        removed = int(np.count_nonzero((original == WALL) & (grid == OPEN)))
        if count_components(grid) != 1:
            self.last_error = "wall removal would break maze connectivity; original kept"
            return original
        self.walls_removed = removed
        self.last_error = None
        return grid

    @staticmethod
    def _normalize(maze_matrix):
        return np.where(maze_matrix == OPEN, OPEN, WALL).astype(np.uint8)

    def _failure(self, message, algorithm=None, size=None):
        self.last_error = message
        return {
            "success": False,
            "error": message,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": algorithm,
            "size": size,
        }
