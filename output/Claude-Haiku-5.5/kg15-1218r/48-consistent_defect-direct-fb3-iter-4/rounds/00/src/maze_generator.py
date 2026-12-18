"""High-level maze generation interface.

Provides DFS and PRIM generation, optional wall removal post-processing and
timing information. Errors are reported in the returned dictionary instead of
raising exceptions (except for remove_walls, which returns a matrix).
"""

import random
import time

import numpy as np

from algorithms.common import (
    bfs_distances,
    normalize_point,
    require_int,
    to_coord_list,
    validate_maze_matrix,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import (
    DEFAULT_DFS_START,
    DEFAULT_PRIM_START,
    PATH_VALUE,
    WALL_VALUE,
)


class MazeGenerator:
    """Generate, post-process and time mazes."""

    DEFAULT_STARTS = {"dfs": DEFAULT_DFS_START, "prim": DEFAULT_PRIM_START}
    ALIASES = {"depth_first": "dfs", "prim's": "prim"}

    def __init__(self, seed=None):
        """Create a generator. Pass seed for reproducible mazes."""
        self._rng = random.Random(seed)

    @classmethod
    def _normalize_algorithm(cls, algorithm):
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string: 'dfs' or 'prim'")
        key = algorithm.strip().lower()
        key = cls.ALIASES.get(key, key)
        if key not in cls.DEFAULT_STARTS:
            raise ValueError(f"unsupported generation algorithm '{algorithm}'; choose 'dfs' or 'prim'")
        return key

    def generate(self, algorithm, size, start_point=None, remove_wall_count=0):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) dimensions of the maze matrix.
            start_point: [row, col]; defaults to [0, 0] for DFS and [1, 1] for PRIM.
            remove_wall_count: optional number of walls to remove afterwards.

        Returns:
            dict with keys: success, algorithm, maze_matrix, start_point,
            end_point, generation_time (seconds), error.
        """
        result = {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": None,
        }
        try:
            name = self._normalize_algorithm(algorithm)
            result["algorithm"] = name
            requested_start = self.DEFAULT_STARTS[name] if start_point is None else start_point
            removals = require_int(remove_wall_count, "remove_wall_count")
            if removals < 0:
                raise ValueError("remove_wall_count must not be negative")

            began = time.perf_counter()
            if name == "dfs":
                maze, start = generate_dfs_maze(size, requested_start, self._rng)
            else:
                maze, start = generate_prim_maze(size, requested_start, self._rng)
            if removals > 0:
                maze = self.remove_walls(maze, removals)
            _, order = bfs_distances(maze, start)
            end = order[-1]
            elapsed = time.perf_counter() - began

            result.update(
                success=True,
                maze_matrix=maze,
                start_point=[int(start[0]), int(start[1])],
                end_point=[int(end[0]), int(end[1])],
                generation_time=elapsed,
            )
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove walls lying between two adjacent path cells.

        Removes min(wall_count, number of candidate walls) walls, so the number
        of removals equals the requested value whenever enough candidates exist.
        Removing walls never disconnects the maze; this is verified afterwards.

        Returns:
            A new numpy array with the selected walls changed from 1 to 0.

        Raises:
            ValueError / TypeError for invalid inputs.
        """
        original = validate_maze_matrix(maze_matrix).copy()
        count = require_int(wall_count, "wall_count")
        if count < 0:
            raise ValueError("wall_count must not be negative")

        maze = original.copy()
        rows, cols = maze.shape
        open_cells = maze == PATH_VALUE
        vertical = np.zeros(maze.shape, dtype=bool)
        horizontal = np.zeros(maze.shape, dtype=bool)
        if rows >= 3:
            vertical[1:-1, :] = open_cells[:-2, :] & open_cells[2:, :]
        if cols >= 3:
            horizontal[:, 1:-1] = open_cells[:, :-2] & open_cells[:, 2:]
        candidates = np.argwhere((vertical | horizontal) & (maze == WALL_VALUE))

        removals = min(count, len(candidates))
        if removals == 0:
            return maze
        chosen = self._rng.sample(range(len(candidates)), removals)
        for index in chosen:
            row, col = candidates[index]
            maze[int(row), int(col)] = PATH_VALUE

        # Connectivity verification: reachable area from a reference cell must not shrink.
        reference = tuple(int(v) for v in np.argwhere(original == PATH_VALUE)[0])
        before = len(bfs_distances(original, reference)[1])
        after = len(bfs_distances(maze, reference)[1])
        if after < before:
            return original
        return maze
