"""Maze generation facade and post-processing (wall removal)."""

import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.grid_utils import (
    check_in_bounds,
    coerce_maze,
    farthest_point,
    is_connected,
    is_integer,
    parse_point,
    parse_size,
)
from algorithms.prim_generator import PrimGenerator

GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}
DEFAULT_START = {"dfs": (0, 0), "prim": (1, 1)}


class MazeGenerator:
    """Generate mazes with DFS or PRIM and post-process them.

    Maze convention: 0 = path, 1 = wall. Coordinates are [row, column].

    Attributes:
        rng (random.Random): default random source.
        generation_time (float): duration of the last generation in seconds.
        last_error (str or None): message of the last failed call.
        removed_count (int): number of walls removed by the last call.
    """

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.generation_time = 0.0
        self.last_error = None
        self.removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); each dimension must be at least 3.
            start_point: [row, col]; defaults to [0, 0] for DFS, [1, 1] for PRIM.
                Points are snapped to the generator's node lattice.
            seed: optional random seed for reproducible output.

        Returns:
            dict with keys success, algorithm, maze_matrix, start_point,
            end_point, generation_time, error.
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
            if not isinstance(algorithm, str):
                raise ValueError("algorithm must be the string 'dfs' or 'prim'")
            name = algorithm.strip().lower()
            if name not in GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm '{algorithm}'; use 'dfs' or 'prim'"
                )
            rows, cols = parse_size(size)
            if start_point is None:
                start_point = DEFAULT_START[name]
            start = parse_point(start_point, "start_point")
            check_in_bounds(start, (rows, cols), "start_point")

            rng = random.Random(seed) if seed is not None else self.rng
            generator = GENERATORS[name](size=(rows, cols), start_point=start, rng=rng)

            t0 = time.perf_counter()
            maze = generator.generate()
            elapsed = time.perf_counter() - t0

            snapped = generator.start
            end = farthest_point(maze, snapped)
            self.generation_time = elapsed
            result.update(
                success=True,
                algorithm=name,
                maze_matrix=maze,
                start_point=[int(snapped[0]), int(snapped[1])],
                end_point=[int(end[0]), int(end[1])],
                generation_time=elapsed,
            )
        except ValueError as exc:
            result["error"] = str(exc)
        self.last_error = result["error"]
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly open walls that lie between two adjacent path cells.

        Exactly min(wall_count, available candidates) walls are removed, so
        the removed count is within the requested value. Connectivity is
        verified after removal; if a connected maze would become disconnected
        the original maze is returned unchanged.

        Returns:
            numpy.ndarray: the optimized maze (same dtype as the input).
            On invalid input the unmodified copy is returned (or an empty
            array for an invalid matrix) and last_error is set.
        """
        self.last_error = None
        self.removed_count = 0
        try:
            maze = coerce_maze(maze_matrix).copy()
        except ValueError as exc:
            self.last_error = str(exc)
            return np.zeros((0, 0), dtype=np.uint8)
        if not is_integer(wall_count) or wall_count < 0:
            self.last_error = "wall_count must be a non-negative integer"
            return maze

        rng = random.Random(seed) if seed is not None else self.rng
        rows, cols = maze.shape
        if rows < 3 or cols < 3:
            return maze

        inner_walls = maze[1:-1, 1:-1] == 1
        vertical = (maze[:-2, 1:-1] == 0) & (maze[2:, 1:-1] == 0)
        horizontal = (maze[1:-1, :-2] == 0) & (maze[1:-1, 2:] == 0)
        mask = inner_walls & (vertical | horizontal)
        candidates = [(int(r) + 1, int(c) + 1) for r, c in np.argwhere(mask)]

        count = min(int(wall_count), len(candidates))
        chosen = rng.sample(candidates, count)

        result = maze.copy()
        for row, col in chosen:
            result[row, col] = 0

        if is_connected(maze) and not is_connected(result):
            self.last_error = "wall removal would disconnect the maze; no walls removed"
            return maze

        self.removed_count = count
        return result
