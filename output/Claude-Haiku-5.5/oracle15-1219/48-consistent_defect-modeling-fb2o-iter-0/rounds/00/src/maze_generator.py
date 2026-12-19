"""Maze generation facade and wall-removal post-processing."""

from __future__ import annotations

import random
from time import perf_counter

import numpy as np

from algorithms.common import (
    count_components,
    ensure_maze,
    is_plain_int,
    to_coord,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator


class MazeGenerator:
    """Front-end for DFS and PRIM maze generation plus wall removal."""

    ALGORITHMS = {"dfs": DFSGenerator, "prim": PrimGenerator}
    DEFAULT_START = {"dfs": [0, 0], "prim": [1, 1]}

    def __init__(self, seed=None) -> None:
        self.seed = seed

    @staticmethod
    def _failure(message: str) -> dict:
        return {
            "success": False,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": None,
            "error": message,
        }

    def generate(self, algorithm, size, start_point=None, seed=None) -> dict:
        """Generate a maze.

        algorithm: "dfs" or "prim".
        size: int or (rows, columns).
        start_point: [row, column]; defaults to [0, 0] for DFS and [1, 1] for PRIM.
        Returns a dict with keys maze_matrix, start_point, end_point,
        generation_time, algorithm, success and error.
        """
        try:
            if not isinstance(algorithm, str):
                raise ValueError(f"algorithm must be a string, got {type(algorithm).__name__}")
            key = algorithm.strip().lower()
            if key not in self.ALGORITHMS:
                raise ValueError(
                    f"Unsupported generation algorithm {algorithm!r}; choose 'dfs' or 'prim'"
                )
            if start_point is None:
                start_point = self.DEFAULT_START[key]
            start = to_coord(start_point, "start_point")
            used_seed = self.seed if seed is None else seed
            generator = self.ALGORITHMS[key](size, start, seed=used_seed)
            begin = perf_counter()
            matrix = generator.generate()
            elapsed = perf_counter() - begin
            return {
                "success": True,
                "maze_matrix": matrix,
                "start_point": list(generator.start_point),
                "end_point": list(generator.end_point),
                "generation_time": float(elapsed),
                "algorithm": key,
                "error": None,
            }
        except ValueError as exc:
            return self._failure(str(exc))
        except Exception as exc:  # keep the program alive on unexpected failures
            return self._failure(f"Unexpected generation error: {exc}")

    def remove_walls(self, maze_matrix, wall_count, seed=None) -> np.ndarray:
        """Remove up to wall_count interior walls that separate two path cells.

        Walls whose two opposite neighbours are both paths are candidates.
        Removing them only adds passages, so connectivity is preserved; the
        number of removed walls equals wall_count unless fewer candidates exist.
        Raises ValueError with a message for invalid input.
        """
        if not is_plain_int(wall_count):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        arr = ensure_maze(maze_matrix)
        result = arr.copy()
        rows, cols = arr.shape
        open_mask = arr == 0

        vert = np.zeros(arr.shape, dtype=bool)
        horz = np.zeros(arr.shape, dtype=bool)
        if rows > 2 and cols > 2:
            vert[1:-1, 1:-1] = open_mask[:-2, 1:-1] & open_mask[2:, 1:-1]
            horz[1:-1, 1:-1] = open_mask[1:-1, :-2] & open_mask[1:-1, 2:]
        mask = (arr == 1) & (vert | horz)
        mask[0, :] = False
        mask[-1, :] = False
        mask[:, 0] = False
        mask[:, -1] = False
        candidates = np.argwhere(mask)

        count = min(int(wall_count), len(candidates))
        rng = random.Random(self.seed if seed is None else seed)
        chosen = rng.sample(range(len(candidates)), count) if count > 0 else []
        for idx in chosen:
            r, c = candidates[idx]
            result[r, c] = 0

        before = count_components(arr)
        after = count_components(result)
        if after > before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")
        return result
