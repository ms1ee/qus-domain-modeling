"""Maze generation facade and post-processing (wall removal).

Output convention: 0 = path, 1 = wall.
"""

import random
import numbers

import numpy as np

import config
from algorithms.common import (
    OPEN_VALUE,
    WALL_VALUE,
    coerce_maze_matrix,
    count_components,
    normalize_point,
)
from algorithms.dfs_generator import dfs_generate
from algorithms.prim_generator import prim_generate


class MazeGenerator:
    """Generate mazes with DFS or PRIM and remove walls from existing mazes."""

    GENERATORS = {"dfs": dfs_generate, "prim": prim_generate}

    def __init__(self, seed=None):
        self.seed = seed
        self._rng = random.Random(seed)
        self.last_removed_walls = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        algorithm: "dfs" or "prim".
        size: int or (rows, cols).
        start_point: [row, col]; defaults to [0,0] for DFS and [1,1] for PRIM.

        Returns a dict with success, maze_matrix, start_point, end_point,
        generation_time, algorithm and error (None on success). Invalid input
        produces success=False and a descriptive error message.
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
                raise TypeError("algorithm must be a string: 'dfs' or 'prim'")
            name = algorithm.strip().lower()
            if name not in self.GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm '{algorithm}'; "
                    f"choose from {config.SUPPORTED_GENERATORS}"
                )
            if start_point is None:
                start = config.DFS_DEFAULT_START if name == "dfs" else config.PRIM_DEFAULT_START
            else:
                start = normalize_point(start_point, "start_point")
            gen_seed = seed if seed is not None else self._rng.randrange(2 ** 32)
            output = self.GENERATORS[name](size, start, seed=gen_seed)
            result.update(
                success=True,
                algorithm=name,
                maze_matrix=output["maze_matrix"],
                start_point=output["start_point"],
                end_point=output["end_point"],
                generation_time=output["generation_time"],
            )
        except Exception as exc:  # keep the program running on bad input
            result["error"] = f"maze generation failed: {exc}"
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Remove wall_count interior walls (1 becomes 0).

        Primary candidates are walls lying between two adjacent path cells
        (horizontally or vertically). Border walls are never removed. If there
        are fewer primary candidates than requested, the remainder is filled with
        interior walls that touch at least one path cell; opening such a wall
        attaches a new cell to an existing region, so connectivity is preserved.
        The component count is verified after removal. If fewer eligible walls
        exist than requested, all eligible walls are removed and
        self.last_removed_walls reflects the actual count.

        Returns a new numpy.ndarray with dtype uint8. Raises TypeError or
        ValueError on invalid input.
        """
        maze = coerce_maze_matrix(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, numbers.Integral):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        result = maze.astype(np.uint8, copy=True)
        rows, cols = result.shape
        primary = []
        secondary = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if result[row, col] != WALL_VALUE:
                    continue
                horizontal = result[row, col - 1] == OPEN_VALUE and result[row, col + 1] == OPEN_VALUE
                vertical = result[row - 1, col] == OPEN_VALUE and result[row + 1, col] == OPEN_VALUE
                if horizontal or vertical:
                    primary.append((row, col))
                elif (
                    result[row, col - 1] == OPEN_VALUE
                    or result[row, col + 1] == OPEN_VALUE
                    or result[row - 1, col] == OPEN_VALUE
                    or result[row + 1, col] == OPEN_VALUE
                ):
                    secondary.append((row, col))

        requested = int(wall_count)
        primary_count = min(requested, len(primary))
        chosen = self._rng.sample(primary, primary_count) if primary_count else []
        remaining = requested - primary_count
        if remaining > 0 and secondary:
            extra = min(remaining, len(secondary))
            chosen.extend(self._rng.sample(secondary, extra))

        before = count_components(result)
        for row, col in chosen:
            result[row, col] = OPEN_VALUE
        after = count_components(result)
        if after > before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")

        self.last_removed_walls = len(chosen)
        return result
