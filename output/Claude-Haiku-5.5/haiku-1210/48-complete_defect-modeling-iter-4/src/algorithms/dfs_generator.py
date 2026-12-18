"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

from maze_utils import DIRECTIONS


class DFSGenerator:
    """Generate perfect mazes with an iterative randomised DFS.

    Attributes:
        maze_map: uint8 matrix of shape (2*rows+1, 2*cols+1); 0 open, 1 wall.
        maze_state: matrix of cell visit status (0 unvisited, 1 visited).
        memory: stack of cell coordinates describing the DFS state.
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = None
        self.maze_state = None
        self.memory = []

    def generate(self, cell_rows, cell_cols, start_cell):
        """Generate a maze made of ``cell_rows`` x ``cell_cols`` cells.

        Args:
            cell_rows: number of cell rows.
            cell_cols: number of cell columns.
            start_cell: (row, col) cell index where carving starts.

        Returns:
            numpy.ndarray of dtype uint8 with values 0 and 1.
        """
        rows, cols = 2 * cell_rows + 1, 2 * cell_cols + 1
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)
        self.memory = []

        sr, sc = start_cell
        self.maze_state[sr, sc] = 1
        self.maze_map[2 * sr + 1, 2 * sc + 1] = 0
        self.memory.append((sr, sc))

        while self.memory:
            r, c = self.memory[-1]
            unvisited = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < cell_rows and 0 <= nc < cell_cols and self.maze_state[nr, nc] == 0:
                    unvisited.append((nr, nc, dr, dc))
            if not unvisited:
                self.memory.pop()  # backtrack
                continue
            nr, nc, dr, dc = self.rng.choice(unvisited)
            # Open the wall between current cell and chosen neighbour.
            self.maze_map[2 * r + 1 + dr, 2 * c + 1 + dc] = 0
            self.maze_map[2 * nr + 1, 2 * nc + 1] = 0
            self.maze_state[nr, nc] = 1
            self.memory.append((nr, nc))

        return self.maze_map.copy()
