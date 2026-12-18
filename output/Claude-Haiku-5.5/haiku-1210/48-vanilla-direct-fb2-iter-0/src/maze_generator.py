"""Maze generation (DFS / PRIM), endpoint selection and wall removal."""

import random
import time

import numpy as np

from algorithms.common import (
    check_maze_array,
    count_components,
    find_farthest_node,
    to_list,
    to_open_grid,
)
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze


class MazeGenerator:
    """Generate perfect mazes and post-process them by removing walls."""

    ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: [row, col] start (default [0, 0]).

        Returns:
            dict with success (bool), error (str or None), algorithm, maze_matrix
            (uint8 ndarray of 0/1), start_point ([row, col]), end_point
            ([row, col], the reachable cell farthest from the start),
            generation_time (seconds) and size ([rows, cols]).
        """
        result = {
            "success": False,
            "error": None,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "size": None,
        }
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in self.ALGORITHMS:
            result["error"] = f"unsupported algorithm {algorithm!r}; choose from dfs, prim"
            return result

        began = time.perf_counter()
        try:
            if name == "dfs":
                maze, start = generate_dfs_maze(size, start_point, self._rng)
            else:
                maze, start = generate_prim_maze(size, start_point, self._rng)
        except (ValueError, TypeError) as exc:
            result["error"] = str(exc)
            return result
        elapsed = time.perf_counter() - began

        open_grid = to_open_grid(maze)
        end = find_farthest_node(open_grid, start)
        result.update(
            {
                "success": True,
                "algorithm": name,
                "maze_matrix": maze,
                "start_point": to_list(start),
                "end_point": to_list(end),
                "generation_time": elapsed,
                "size": [int(maze.shape[0]), int(maze.shape[1])],
            }
        )
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly open a number of walls and return the new maze matrix.

        Only walls adjacent to at least one path cell are candidates, so every
        removal keeps the maze connected. Connectivity is verified afterwards.
        If wall_count exceeds the number of candidates, all candidates are
        removed. The number of removed walls is stored in last_removed_count.

        Raises:
            ValueError: for invalid maze matrices or negative/non-integer counts.
            RuntimeError: if connectivity unexpectedly decreases.
        """
        maze = check_maze_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        maze = maze.astype(np.uint8, copy=True)
        rows, cols = maze.shape
        before = count_components(to_open_grid(maze))

        candidates = []
        for r in range(rows):
            for c in range(cols):
                if maze[r, c] != 1:
                    continue
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == 0:
                        candidates.append((r, c))
                        break

        count = min(int(wall_count), len(candidates))
        for r, c in self._rng.sample(candidates, count):
            maze[r, c] = 0

        after = count_components(to_open_grid(maze))
        if after > before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")
        self.last_removed_count = count
        return maze
