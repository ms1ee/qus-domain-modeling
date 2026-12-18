"""High-level maze generation API: generation and wall removal."""

import time

import numpy as np

from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import (
    DEFAULT_DFS_START,
    DEFAULT_PRIM_START,
    GENERATOR_ALGORITHMS,
    PATH,
    WALL,
    normalize_algorithm,
)
from utils.grid_utils import as_int, bfs_distances, open_mask, to_maze_array


class MazeGenerator:
    """Generate mazes and post-process them."""

    def __init__(self):
        self._generators = {
            "dfs": (generate_dfs_maze, DEFAULT_DFS_START),
            "prim": (generate_prim_maze, DEFAULT_PRIM_START),
        }

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, columns).
            start_point: [row, column]; defaults to [0,0] for DFS and [1,1] for PRIM.
            seed: optional random seed.

        Returns:
            dict with success, algorithm, maze_matrix, start_point, end_point,
            generation_time, shape and error. On failure maze_matrix is None
            and error describes the problem.
        """
        try:
            name = normalize_algorithm(algorithm, GENERATOR_ALGORITHMS)
        except ValueError as exc:
            return self._failure(str(algorithm), str(exc))

        func, default_start = self._generators[name]
        if start_point is None:
            start_point = default_start
        try:
            result = func(size, start_point, seed)
        except (ValueError, TypeError) as exc:
            return self._failure(name, f"maze generation failed: {exc}")

        maze = result["maze_matrix"]
        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": result["start_point"],
            "end_point": result["end_point"],
            "generation_time": result["generation_time"],
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove walls that lie between two adjacent path cells.

        A wall is a candidate when its opposite horizontal or vertical
        neighbours are both open. Up to ``wall_count`` candidates are chosen
        at random and turned into path cells (1 -> 0). If fewer candidates
        exist than requested, all of them are removed.

        Connectivity is verified: every cell reachable before removal is still
        reachable afterwards.

        Returns:
            numpy.ndarray with the same shape and dtype as the input.

        Raises:
            ValueError: on invalid matrix or negative/non-integer wall_count.
        """
        arr = to_maze_array(maze_matrix)
        count = as_int(wall_count, "wall_count")
        if count < 0:
            raise ValueError(f"wall_count must be non-negative, got {count}")

        maze = arr.copy()
        open_arr = maze == PATH
        rows, cols = maze.shape

        vertical = np.zeros_like(open_arr)
        vertical[1:-1, :] = open_arr[:-2, :] & open_arr[2:, :]
        horizontal = np.zeros_like(open_arr)
        horizontal[:, 1:-1] = open_arr[:, :-2] & open_arr[:, 2:]
        candidates = (maze == WALL) & (vertical | horizontal)

        ys, xs = np.nonzero(candidates)
        total = len(ys)
        k = min(count, total)
        rng = np.random.default_rng(seed)
        if k > 0:
            chosen = rng.choice(total, size=k, replace=False)
            maze[ys[chosen], xs[chosen]] = PATH

        open_cells = np.argwhere(open_arr)
        if len(open_cells) > 0:
            origin = (int(open_cells[0][0]), int(open_cells[0][1]))
            before = bfs_distances(open_mask(arr), origin)
            after = bfs_distances(open_mask(maze), origin)
            if not set(before).issubset(after):
                raise RuntimeError("wall removal broke maze connectivity")
        return maze

    @staticmethod
    def _failure(algorithm, message):
        return {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "shape": None,
            "error": message,
        }
