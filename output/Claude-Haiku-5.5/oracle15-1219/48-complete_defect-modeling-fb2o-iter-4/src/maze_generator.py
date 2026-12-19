"""Maze generation facade: DFS and Prim generators plus wall removal."""

import random
import time

import numpy as np

from algorithms.common import (
    UNIT_DIRECTIONS,
    count_open_components,
    end_cell,
    normalize_point,
    validate_grid,
    validate_size,
    aligned_start,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config


class MazeGenerator:
    """Generates mazes with the DFS or Prim algorithm and post-processes them.

    Attributes:
        size: size of the most recently generated maze.
        start_point: cell-aligned start of the most recently generated maze.
    """

    ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed=None, config=None):
        self.config = config if config is not None else Config()
        self.rng = random.Random(seed)
        self.dfs_generator = DFSGenerator(self.rng)
        self.prim_generator = PrimGenerator(self.rng)
        self.size = None
        self.start_point = None
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: maze dimension (matrix is size x size, size >= 3).
            start_point: [row, column] start; defaults to the configured start.

        Returns:
            dict with keys maze_matrix (numpy uint8 array or None), start_point,
            end_point, generation_time, algorithm and error (None on success).
        """
        result = {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": algorithm,
            "error": None,
        }
        try:
            if not isinstance(algorithm, str):
                raise TypeError("algorithm must be a string: 'dfs' or 'prim'")
            name = algorithm.strip().lower()
            if name not in self.ALGORITHMS:
                raise ValueError(f"unknown generation algorithm '{algorithm}'; use 'dfs' or 'prim'")
            size = validate_size(size)
            if start_point is None:
                start_point = self.config.default_start_point
            normalize_point(start_point, (size, size), "start_point")
            start = aligned_start(start_point, size)

            generator = self.dfs_generator if name == "dfs" else self.prim_generator
            began = time.perf_counter()
            matrix = generator.generate(size, start)
            elapsed = time.perf_counter() - began

            self.size = size
            self.start_point = [start[0], start[1]]
            result.update(
                maze_matrix=matrix,
                start_point=[start[0], start[1]],
                end_point=end_cell(size),
                generation_time=float(elapsed),
                algorithm=name,
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls while keeping open cells connected.

        Args:
            maze_matrix: original maze matrix (0 open, 1 wall).
            wall_count: number of walls to try to remove (non-negative int).

        Returns:
            New uint8 maze matrix with walls removed.

        Raises:
            TypeError / ValueError for invalid input, RuntimeError if no wall
            could be removed or verification fails.
        """
        grid = validate_grid(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        wall_count = int(wall_count)
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = grid.shape
        original_walls = int(np.count_nonzero(grid))
        components_before = count_open_components(grid == 0)

        result = grid.copy()
        candidates = [
            (row, col)
            for row in range(1, rows - 1)
            for col in range(1, cols - 1)
            if result[row, col] == 1
        ]
        self.rng.shuffle(candidates)

        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            # Removing a wall that touches an open cell keeps connectivity intact.
            touches_open = any(
                result[row + d_row, col + d_col] == 0 for d_row, d_col in UNIT_DIRECTIONS
            )
            if not touches_open:
                continue
            result[row, col] = 0
            removed += 1

        components_after = count_open_components(result == 0)
        if components_after > components_before:
            raise RuntimeError("wall removal broke maze connectivity")
        if int(np.count_nonzero(result)) != original_walls - removed:
            raise RuntimeError("wall removal verification failed")
        if wall_count > 0 and removed == 0:
            raise RuntimeError("no removable walls found in the maze")

        self.last_removed_count = removed
        return result
