"""Depth-first-search (recursive backtracker) maze generator."""

import random
import time

import numpy as np

from algorithms.base import (
    finalize_generated_maze,
    normalize_generation_start,
    normalize_size,
)


class DFSGenerator:
    """Generate an acyclic, connected maze using a DFS with an explicit memory stack.

    Two matrices are built for the maze shape:
      * ``maze_map``   - the maze itself (1 = wall, 0 = path)
      * ``maze_state`` - visit status of each cell (1 = visited)
    The ``memory`` list holds the DFS path; unvisited neighbours of the top
    node are chosen at random, and the top node is popped when it is stuck.
    """

    ALGORITHM = "dfs"
    _STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))

    def generate(self, size, start_point=None, rng=None):
        """Generate a maze.

        Args:
            size: int or (rows, cols); normalised to odd dimensions >= 3.
            start_point: [row, col] start coordinate (default [0, 0]).
            rng: optional random.Random instance for reproducibility.

        Returns:
            dict with maze_matrix (uint8 ndarray), start_point, end_point,
            generation_time, size and algorithm.

        Raises:
            ValueError: for invalid size or start point.
        """
        rng = rng if rng is not None else random.Random()
        rows, cols = normalize_size(size)
        start = normalize_generation_start(start_point, rows, cols)

        began = time.perf_counter()
        maze_map = np.ones((rows, cols), dtype=np.uint8)
        maze_state = np.zeros((rows, cols), dtype=np.uint8)

        memory = [(start[0], start[1])]
        maze_state[start[0], start[1]] = 1
        maze_map[start[0], start[1]] = 0

        while memory:
            row, col = memory[-1]
            candidates = []
            for d_row, d_col in self._STEPS:
                n_row = row + d_row
                n_col = col + d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and maze_state[n_row, n_col] == 0:
                    candidates.append((n_row, n_col))
            if not candidates:
                memory.pop()
                continue
            n_row, n_col = rng.choice(candidates)
            # Knock down the wall between the two cells (midpoint)
            maze_map[(row + n_row) // 2, (col + n_col) // 2] = 0
            maze_state[n_row, n_col] = 1
            maze_map[n_row, n_col] = 0
            memory.append((n_row, n_col))

        elapsed = time.perf_counter() - began
        result = finalize_generated_maze(maze_map, start)
        result.update({
            "generation_time": elapsed,
            "size": [rows, cols],
            "algorithm": self.ALGORITHM,
        })
        return result
