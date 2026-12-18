"""Depth-first search (recursive backtracker) maze generation."""
import random
import time

import numpy as np

from algorithms.grid_utils import DIRECTIONS, cell_grid_shape, snap_to_cell, validate_size


class DFSGenerator:
    """Generates perfect (acyclic, connected) mazes with randomized DFS.

    Attributes:
        memory: stack of logical cells used for DFS backtracking.
        maze_map: the generated maze matrix (uint8, 0 = path, 1 = wall).
        maze_state: visit status matrix over logical cells (0 = unvisited).
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.memory = []
        self.maze_map = None
        self.maze_state = None

    def generate(self, size, start_point=(0, 0)):
        """Generate a maze of the given matrix size.

        Args:
            size: int or (rows, cols) matrix dimensions.
            start_point: [row, col] starting point; snapped to the nearest cell.

        Returns:
            dict with maze_matrix, start_point, end_point and generation_time.
        """
        began = time.perf_counter()
        rows, cols = validate_size(size)
        n_rows, n_cols = cell_grid_shape(rows, cols)
        start_cell = snap_to_cell(start_point, rows, cols, "start_point")

        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((n_rows, n_cols), dtype=np.uint8)
        self.memory = [start_cell]
        self._open_cell(start_cell)

        while self.memory:
            cr, cc = self.memory[-1]
            options = [
                (dr, dc)
                for dr, dc in DIRECTIONS
                if 0 <= cr + dr < n_rows
                and 0 <= cc + dc < n_cols
                and self.maze_state[cr + dr, cc + dc] == 0
            ]
            if not options:
                self.memory.pop()
                continue
            dr, dc = self.rng.choice(options)
            nr, nc = cr + dr, cc + dc
            # Open the wall between the current cell and the chosen neighbour.
            self.maze_map[2 * cr + 1 + dr, 2 * cc + 1 + dc] = 0
            self._open_cell((nr, nc))
            self.memory.append((nr, nc))

        elapsed = time.perf_counter() - began
        start_matrix = [2 * start_cell[0] + 1, 2 * start_cell[1] + 1]
        end_matrix = [2 * (n_rows - 1) + 1, 2 * (n_cols - 1) + 1]
        return {
            "maze_matrix": self.maze_map,
            "start_point": start_matrix,
            "end_point": end_matrix,
            "generation_time": float(elapsed),
        }

    def _open_cell(self, cell):
        """Mark a logical cell as visited and open its matrix position."""
        r, c = cell
        self.maze_state[r, c] = 1
        self.maze_map[2 * r + 1, 2 * c + 1] = 0
