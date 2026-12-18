"""High-level maze generation facade.

Provides the DFS and PRIM generators plus post-processing wall removal.
"""

import random
import time

from algorithms.common import (
    farthest_point,
    is_fully_connected,
    is_int,
    open_neighbors,
    parse_point,
    parse_size,
    to_matrix,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator

GENERATORS = {
    "dfs": DFSGenerator,
    "prim": PrimGenerator,
}


class MazeGenerator:
    """Generate mazes and optionally remove walls.

    Attributes:
        seed: default random seed (None for non-deterministic output).
        last_removed_count: number of walls removed by the last successful
            call to remove_walls.
        last_connected: connectivity verification result of the last
            successful remove_walls call.
        last_error: error message from the last failed remove_walls call
            (None if it succeeded).
    """

    def __init__(self, seed=None):
        self.seed = seed
        self._rng = random.Random(seed)
        self.last_removed_count = 0
        self.last_connected = None
        self.last_error = None

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: [row, col] starting point, default [0, 0]. The
                returned start_point is the requested one. If it does not lie
                on a maze cell (odd row or column), a short corridor is carved
                from it to the nearest cell so the maze stays connected.
            seed: optional random seed for this call.

        Returns:
            dict with keys: success, algorithm, maze_matrix (numpy uint8),
            start_point, end_point, generation_time, error.
        """
        result = {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": None,
        }
        try:
            name = str(algorithm).lower()
            if name not in GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm '{algorithm}'; choose from dfs, prim"
                )
            rows, cols = parse_size(size)
            if start_point is None:
                start_point = [0, 0]
            start_r, start_c = parse_point(start_point, rows, cols, "start_point")
            snapped = [start_r // 2 * 2, start_c // 2 * 2]
            use_seed = self.seed if seed is None else seed

            generator = GENERATORS[name](rows, cols, snapped, seed=use_seed)
            began = time.perf_counter()
            maze = generator.generate()
            elapsed = time.perf_counter() - began

            # Carve a corridor from the requested start to the nearest cell.
            row, col = start_r, start_c
            maze[row, col] = 0
            while row % 2 == 1:
                row -= 1
                maze[row, col] = 0
            while col % 2 == 1:
                col -= 1
                maze[row, col] = 0

            end = farthest_point(maze, (start_r, start_c))
            result.update(
                success=True,
                algorithm=name,
                maze_matrix=maze,
                start_point=[start_r, start_c],
                end_point=[int(end[0]), int(end[1])],
                generation_time=elapsed,
            )
        except ValueError as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls while keeping the maze connected.

        A wall is only removed if it touches at least one open cell. If the
        input maze was fully connected, this keeps it fully connected; if
        not, a full connectivity check is run before each removal.

        Args:
            maze_matrix: maze matrix (0 open, 1 wall).
            wall_count: number of walls to remove (may be limited by the
                number of candidate walls).
            seed: optional random seed for this call.

        Returns:
            numpy.ndarray (uint8) with the optimised maze, or None if the
            input is invalid. The error message is stored in ``last_error``
            and the number of removed walls in ``last_removed_count``.
        """
        self.last_error = None
        try:
            matrix = to_matrix(maze_matrix)
            if not is_int(wall_count) or wall_count < 0:
                raise ValueError("wall_count must be a non-negative integer")
        except ValueError as exc:
            self.last_error = str(exc)
            self.last_removed_count = 0
            self.last_connected = None
            return None

        rows, cols = matrix.shape
        out = matrix.copy()
        initially_connected = is_fully_connected(out)

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if out[r, c] == 1:
                    candidates.append((r, c))
        rng = self._rng if seed is None else random.Random(seed)
        rng.shuffle(candidates)

        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            if out[r, c] == 0:
                continue
            if not any(True for _ in open_neighbors(out, (r, c))):
                continue
            out[r, c] = 0
            if not initially_connected and not is_fully_connected(out):
                out[r, c] = 1
                continue
            removed += 1

        self.last_removed_count = removed
        self.last_connected = is_fully_connected(out)
        return out
