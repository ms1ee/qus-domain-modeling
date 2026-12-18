"""Public maze generation facade with post-processing (wall removal)."""

import random
import time

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from algorithms.grid_utils import (
    DIRECTIONS,
    coerce_maze,
    count_components,
    farthest_cell,
    parse_coordinate,
    validate_size,
)

GENERATORS = ("dfs", "prim")
DEFAULT_START = [0, 0]


class MazeGenerator:
    """Generate mazes with DFS or PRIM and optionally remove walls.

    Coordinates use the [row, column] convention. The start point is snapped to
    the nearest logical cell (even row and column, rounded down) so that the
    returned start point is always an open cell.

    Attributes:
        seed: default random seed (None for non-deterministic output).
        size: last generated maze size.
        start_point: last generated start point.
        algorithm_name: last algorithm used.
        generation_time: last generation duration in seconds.
        last_removed_count: number of walls removed by the last remove_walls call.
    """

    def __init__(self, seed=None):
        self.seed = seed
        self.size = None
        self.start_point = None
        self.algorithm_name = None
        self.generation_time = 0.0
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: maze side length (>= 3). Even sizes produce size x size matrices
                whose last row/column is a wall border.
            start_point: [row, column] starting point, default [0, 0].
            seed: optional random seed for reproducible output.

        Returns:
            dict with keys maze_matrix (uint8 ndarray), start_point, end_point,
            generation_time, algorithm, size and error (None on success).
            On failure maze_matrix/start_point/end_point are None and error holds the message.
        """
        name = str(algorithm).lower() if algorithm is not None else ""
        try:
            if name not in GENERATORS:
                raise ValueError(
                    f"unsupported algorithm '{algorithm}'; choose from {', '.join(GENERATORS)}"
                )
            size = validate_size(size)
            raw_start = DEFAULT_START if start_point is None else start_point
            row, col = parse_coordinate(raw_start, "start_point")
            if not (0 <= row < size and 0 <= col < size):
                raise ValueError(f"start_point {[row, col]} is out of bounds for size {size}")
            start = (row - row % 2, col - col % 2)

            rng = random.Random(seed if seed is not None else self.seed)
            began = time.perf_counter()
            if name == "dfs":
                matrix = DFSGenerator(size, rng).generate(start)
            else:
                matrix = PrimGenerator(size, rng).generate(start)
            elapsed = time.perf_counter() - began
        except (TypeError, ValueError) as exc:
            self.generation_time = 0.0
            return self._failure(name, str(exc))

        matrix = np.asarray(matrix, dtype=np.uint8)
        end = farthest_cell(matrix == 0, start)

        self.size = size
        self.start_point = list(start)
        self.algorithm_name = name
        self.generation_time = elapsed
        return {
            "maze_matrix": matrix,
            "start_point": list(start),
            "end_point": [int(end[0]), int(end[1])],
            "generation_time": elapsed,
            "algorithm": name,
            "size": size,
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove up to ``wall_count`` interior walls and return the new matrix.

        Only walls touching at least one open cell are removed, so connectivity
        is preserved (the number of connected open regions never increases).
        Border walls are never removed.

        Raises:
            ValueError / TypeError on invalid input.
        """
        arr = coerce_maze(maze_matrix)
        if not np.all((arr == 0) | (arr == 1)):
            raise ValueError("maze matrix must contain only 0 and 1 values")
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {int(wall_count)}")

        maze = arr.astype(np.uint8, copy=True)
        components_before = count_components(maze == 0)
        height, width = maze.shape
        candidates = [
            (row, col)
            for row in range(1, height - 1)
            for col in range(1, width - 1)
            if maze[row, col] == 1
        ]
        rng = random.Random(seed if seed is not None else self.seed)
        rng.shuffle(candidates)

        target = int(wall_count)
        removed = 0
        for row, col in candidates:
            if removed >= target:
                break
            if self._has_open_neighbour(maze, row, col):
                maze[row, col] = 0
                removed += 1

        if count_components(maze == 0) > components_before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")
        self.last_removed_count = removed
        return maze

    @staticmethod
    def _has_open_neighbour(maze, row, col):
        height, width = maze.shape
        for d_row, d_col in DIRECTIONS:
            n_row = row + d_row
            n_col = col + d_col
            if 0 <= n_row < height and 0 <= n_col < width and maze[n_row, n_col] == 0:
                return True
        return False

    def _failure(self, name, message):
        return {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": name or None,
            "size": None,
            "error": message,
        }
