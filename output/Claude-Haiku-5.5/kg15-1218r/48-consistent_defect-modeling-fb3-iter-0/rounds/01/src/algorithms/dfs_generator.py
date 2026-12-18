"""Depth-first (recursive backtracker) maze generation algorithm."""

import time

import numpy as np

from algorithms.common import DIRECTIONS, parse_size, snap_to_cell


class DFSGenerator:
    """Generates a perfect (acyclic, connected) maze using randomized DFS.

    The maze matrix has shape (2*rows+1, 2*cols+1) where rows and cols are the
    number of cells. Cells occupy odd coordinates; walls and passages occupy the
    remaining positions. Value 0 is a path and value 1 is a wall.
    """

    algorithm_name = "dfs"

    def __init__(self):
        self.memory = []
        self.maze_map = None
        self.maze_state = None
        self.generation_time = 0.0

    def generate(self, size, start_point=(0, 0), seed=None):
        """Generate a maze.

        Args:
            size: int or (rows, cols) number of cells.
            start_point: [row, col] matrix coordinate; snapped to the enclosing cell.
            seed: optional random seed.

        Returns:
            dict with maze_matrix (uint8), start_point, end_point, generation_time.

        Raises:
            TypeError / ValueError on invalid input.
        """
        rows, cols = parse_size(size)
        height, width = 2 * rows + 1, 2 * cols + 1
        start_cell = snap_to_cell(start_point, (height, width), (rows, cols), "start_point")
        rng = np.random.default_rng(seed)

        self.maze_map = np.ones((height, width), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=bool)

        began = time.perf_counter()
        s_row, s_col = start_cell
        self.maze_state[s_row, s_col] = True
        self.maze_map[2 * s_row + 1, 2 * s_col + 1] = 0
        self.memory = [start_cell]

        while self.memory:
            row, col = self.memory[-1]
            candidates = []
            for direction, (d_row, d_col) in enumerate(DIRECTIONS):
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < rows and 0 <= n_col < cols and not self.maze_state[n_row, n_col]:
                    candidates.append((direction, n_row, n_col))
            if not candidates:
                self.memory.pop()
                continue
            direction, n_row, n_col = candidates[int(rng.integers(len(candidates)))]
            d_row, d_col = DIRECTIONS[direction]
            # Open the wall between the current cell and the chosen neighbour.
            self.maze_map[2 * row + 1 + d_row, 2 * col + 1 + d_col] = 0
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = 0
            self.maze_state[n_row, n_col] = True
            self.memory.append((n_row, n_col))

        self.generation_time = time.perf_counter() - began
        return {
            "maze_matrix": self.maze_map.copy(),
            "start_point": [2 * s_row + 1, 2 * s_col + 1],
            "end_point": [height - 2, width - 2],
            "generation_time": self.generation_time,
        }
