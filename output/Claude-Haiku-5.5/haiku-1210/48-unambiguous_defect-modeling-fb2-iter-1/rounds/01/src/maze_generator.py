"""Maze generation facade and wall-removal post-processing."""

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    PATH_VALUE,
    WALL_VALUE,
    count_open_components,
    is_plain_int,
    validate_maze_matrix,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator

GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}


class MazeGenerator:
    """Generates mazes with the supported algorithms and removes walls.

    generate() never raises for bad input; it returns a dict with success=False
    and an error message instead.
    """

    def __init__(self, seed=None):
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.memory = []
        self.last_removed = 0

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        algorithm: "dfs" or "prim". size: int or (rows, cols).
        start_point: [row, col] in matrix coordinates, default [0, 0].
        Returns dict with success, error, maze_matrix, start_point, end_point,
        generation_time, algorithm, shape.
        """
        key = str(algorithm).strip().lower() if algorithm is not None else ""
        if key not in GENERATORS:
            return self._error(f"unsupported algorithm {algorithm!r}; supported: dfs, prim")
        if start_point is None:
            start_point = [0, 0]
        generator = GENERATORS[key](rng=self.rng)
        try:
            result = generator.generate(size, start_point)
        except ValueError as exc:
            return self._error(str(exc))
        self.memory = list(generator.memory)
        result.update({
            "success": True,
            "error": None,
            "algorithm": key,
            "shape": [int(v) for v in result["maze_matrix"].shape],
        })
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Remove up to wall_count interior walls at random.

        Only interior walls adjacent to at least one open cell are candidates
        and the outer border is never changed. Each removal is verified: if it
        would increase the number of disconnected regions it is reverted.
        The number of walls actually removed is stored in self.last_removed.

        Raises ValueError for invalid maze_matrix or wall_count.
        """
        maze = validate_maze_matrix(maze_matrix)
        if not is_plain_int(wall_count) or wall_count < 0:
            raise ValueError(f"wall_count must be a non-negative integer, got {wall_count!r}")

        result = np.array(maze, dtype=np.uint8, copy=True)
        rows, cols = result.shape
        self.last_removed = 0

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] == WALL_VALUE and any(
                    result[r + dr, c + dc] == PATH_VALUE for dr, dc in DIRECTIONS
                ):
                    candidates.append((r, c))
        if not candidates or wall_count == 0:
            return result

        base_components = count_open_components(result)
        order = self.rng.permutation(len(candidates))
        for idx in order:
            if self.last_removed >= wall_count:
                break
            r, c = candidates[int(idx)]
            result[r, c] = PATH_VALUE
            if count_open_components(result) > base_components:
                result[r, c] = WALL_VALUE
                continue
            self.last_removed += 1
        return result

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "shape": None,
        }
