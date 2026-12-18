"""Maze generation facade with post-processing (wall removal)."""

import random
from time import perf_counter

import numpy as np

from algorithms.common import (
    count_path_regions,
    farthest_node,
    normalize_size,
    prepare_maze,
    snap_start,
)
from algorithms.dfs_generator import DFSMazeGenerator
from algorithms.prim_generator import PrimMazeGenerator

SUPPORTED_ALGORITHMS = ("dfs", "prim")


def _generation_failure(algorithm, message):
    return {
        "success": False,
        "error": message,
        "algorithm": algorithm,
        "size": None,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
    }


class MazeGenerator:
    """Generates perfect mazes with DFS or Prim and optionally removes walls."""

    def __init__(self, seed=None):
        self.seed = seed
        self._rng = random.Random(seed)
        self.algorithm_name = None
        self.size = None
        self.wall_count = 0
        self.removed_count = 0

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); minimum 3 per dimension.
            start_point: [row, column]; defaults to [0, 0]. Odd coordinates are
                snapped to the cell lattice (even indices) and the snapped value
                is returned as start_point.

        Returns:
            dict with success, error, maze_matrix (uint8, 0 path / 1 wall),
            start_point, end_point, generation_time, size, algorithm.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else str(algorithm)
        if name not in SUPPORTED_ALGORITHMS:
            return _generation_failure(
                name, f"unsupported algorithm {algorithm!r}; choose from dfs, prim"
            )
        try:
            rows, cols = normalize_size(size)
            start = snap_start(start_point, rows, cols)
        except ValueError as exc:
            return _generation_failure(name, str(exc))

        if name == "dfs":
            generator = DFSMazeGenerator(self._rng)
        else:
            generator = PrimMazeGenerator(self._rng)

        began = perf_counter()
        maze = np.array(generator.generate(rows, cols, start), dtype=np.uint8)
        elapsed = perf_counter() - began
        end = farthest_node(maze, start)

        self.algorithm_name = name
        self.size = (rows, cols)
        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "size": [rows, cols],
            "maze_matrix": maze,
            "start_point": list(start),
            "end_point": list(end),
            "generation_time": float(elapsed),
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly open interior walls adjacent to path cells.

        Only walls are opened, so existing path cells never lose connectivity.
        Exactly min(wall_count, available candidates) walls are removed; the
        result is verified to not create new disconnected regions.

        Raises:
            ValueError: for invalid maze matrices or wall counts.

        Returns:
            uint8 numpy array with the removed walls turned into paths (0).
        """
        maze = prepare_maze(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        original = maze.copy()
        rows, cols = maze.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] != 1:
                    continue
                neighbours = ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1))
                if any(maze[nr, nc] == 0 for nr, nc in neighbours):
                    candidates.append((r, c))

        self._rng.shuffle(candidates)
        for r, c in candidates[: int(wall_count)]:
            maze[r, c] = 0

        if count_path_regions(maze) > count_path_regions(original):
            # Safety fallback: never return a maze with new disconnected regions.
            maze = original.copy()

        self.wall_count = int(wall_count)
        self.removed_count = int(np.count_nonzero(original) - np.count_nonzero(maze))
        return maze
