"""High-level maze generation facade (DFS and Prim algorithms, wall removal)."""

import random
import time

import numpy as np

from algorithms.base import coerce_grid, coerce_point, reachable_cells, validate_size
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import DEFAULT_START_POINT, PATH_VALUE, WALL_VALUE, normalize_algorithm_name


class MazeGenerator:
    """Generates mazes and removes walls to create loops.

    Coordinates returned by generate() are matrix coordinates [row, column].
    The start_point argument is a cell coordinate in [0, size) space.
    """

    GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, seed=None):
        self.seed = seed
        self.last_removed_count = 0

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "algorithm": None,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }

    def generate(self, algorithm, size, start_point=None):
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: number of cells per side (positive int).
            start_point: [row, col] starting cell in cell space, default [0, 0].

        Returns:
            dict: success, error, algorithm, size, maze_matrix (uint8 ndarray of 0/1),
                  start_point ([row, col] matrix coordinates), end_point (matrix coordinates),
                  generation_time (seconds).
        """
        try:
            key = normalize_algorithm_name(algorithm)
            if key not in self.GENERATORS:
                return self._failure(
                    f"unsupported generation algorithm {algorithm!r}; choose from {sorted(self.GENERATORS)}"
                )
            n = validate_size(size)
            if start_point is None:
                start_point = list(DEFAULT_START_POINT)
            s_row, s_col = coerce_point(start_point, "start_point")
            if not (0 <= s_row < n and 0 <= s_col < n):
                return self._failure(f"start_point {[s_row, s_col]} is out of bounds for size {n}")

            generator = self.GENERATORS[key](seed=self.seed)
            began = time.perf_counter()
            maze = generator.generate(n, [s_row, s_col])
            elapsed = time.perf_counter() - began

            return {
                "success": True,
                "error": None,
                "algorithm": key,
                "size": n,
                "maze_matrix": maze,
                "start_point": [2 * s_row + 1, 2 * s_col + 1],
                "end_point": [2 * n - 1, 2 * n - 1],
                "generation_time": float(elapsed),
            }
        except Exception as exc:  # keep the program from crashing on unexpected input
            return self._failure(f"generation failed: {exc}")

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls to create loops while keeping the maze connected.

        Only interior walls adjacent to at least two open cells are candidates.
        Each removal is verified: if connectivity of open cells would break, it is reverted.

        Args:
            maze_matrix: 2-D numeric array with 0 (path) and 1 (wall).
            wall_count: number of walls to try to remove (non-negative int).

        Returns:
            numpy.ndarray: optimized maze matrix (uint8). The number of walls actually
            removed is stored in self.last_removed_count.

        Raises:
            TypeError / ValueError for invalid arguments or a disconnected input maze.
        """
        grid = coerce_grid(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        result = np.array(grid, dtype=np.uint8, copy=True)
        result[result != WALL_VALUE] = PATH_VALUE
        open_cells = np.argwhere(result == PATH_VALUE)
        if open_cells.size == 0:
            raise ValueError("maze has no open cells")
        origin = (int(open_cells[0][0]), int(open_cells[0][1]))
        total_open = len(open_cells)
        if len(reachable_cells(result, origin)) != total_open:
            raise ValueError("input maze is disconnected; walls cannot be removed safely")

        h, w = result.shape
        candidates = []
        for row in range(1, h - 1):
            for col in range(1, w - 1):
                if result[row, col] == WALL_VALUE:
                    open_neighbours = sum(
                        1 for d_r, d_c in ((-1, 0), (1, 0), (0, -1), (0, 1))
                        if result[row + d_r, col + d_c] == PATH_VALUE
                    )
                    if open_neighbours >= 2:
                        candidates.append((row, col))

        rng = random.Random(self.seed)
        rng.shuffle(candidates)

        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            if result[row, col] != WALL_VALUE:
                continue
            result[row, col] = PATH_VALUE
            if len(reachable_cells(result, origin)) != total_open + removed + 1:
                result[row, col] = WALL_VALUE  # revert: connectivity would break
                continue
            removed += 1

        self.last_removed_count = removed
        return result
