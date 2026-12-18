"""Depth-first search (recursive backtracker) maze generator."""

import random
import time

import numpy as np

from maze_utils import (find_farthest_point, normalize_point, normalize_size,
                        snap_to_cell)


class DFSGenerator:
    """Generates perfect mazes with an iterative depth-first search.

    maze_map   : maze-shaped uint8 matrix (1 = wall, 0 = path)
    maze_state : maze-shaped uint8 matrix of visit status (1 = visited cell)
    memory     : list of recorded DFS actions ("visit"/"backtrack", row, col)
    """

    ALGORITHM_NAME = "dfs"

    def __init__(self):
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze.

        Returns a dict with keys maze_matrix, start_point ([row, col]),
        end_point ([row, col], farthest open cell from the start),
        generation_time (seconds) and algorithm_name.
        """
        shape = normalize_size(size)
        rows, cols = shape
        if start_point is None:
            start_point = (0, 0)
        start = normalize_point(start_point, shape, "start_point")
        cell = snap_to_cell(start, shape)

        rng = random.Random(seed)
        self.maze_map = np.ones(shape, dtype=np.uint8)
        self.maze_state = np.zeros(shape, dtype=np.uint8)
        self.memory = []

        began = time.perf_counter()
        self.maze_map[cell] = 0
        self.maze_state[cell] = 1
        stack = [cell]
        self.memory.append(("visit", cell[0], cell[1]))

        while stack:
            row, col = stack[-1]
            candidates = []
            for d_row, d_col in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                n_row, n_col = row + d_row, col + d_col
                if (1 <= n_row <= rows - 2 and 1 <= n_col <= cols - 2
                        and self.maze_state[n_row, n_col] == 0):
                    candidates.append((n_row, n_col))
            if not candidates:
                stack.pop()
                self.memory.append(("backtrack", row, col))
                continue
            n_row, n_col = rng.choice(candidates)
            # Knock down the wall between the current cell and the chosen one.
            self.maze_map[(row + n_row) // 2, (col + n_col) // 2] = 0
            self.maze_map[n_row, n_col] = 0
            self.maze_state[n_row, n_col] = 1
            stack.append((n_row, n_col))
            self.memory.append(("visit", n_row, n_col))

        elapsed = time.perf_counter() - began
        maze = self.maze_map.copy()
        end = find_farthest_point(maze, cell)
        return {
            "maze_matrix": maze,
            "start_point": [int(cell[0]), int(cell[1])],
            "end_point": [int(end[0]), int(end[1])],
            "generation_time": float(elapsed),
            "algorithm_name": self.ALGORITHM_NAME,
        }
