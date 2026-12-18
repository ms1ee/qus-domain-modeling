"""Prim's algorithm maze generation using a per-cell wall-status vector."""

import numpy as np

from .base_generator import BaseGenerator, cell_grid_shape
from .common import DIRECTIONS

# Channels of the per-cell status vector (depth 5).
VISITED = 0
WALL_UP = 1
WALL_DOWN = 2
WALL_LEFT = 3
WALL_RIGHT = 4

# For a move (dr, dc) from one cell to another: (channel on source, channel on target).
DIR_CHANNELS = {
    (-1, 0): (WALL_UP, WALL_DOWN),
    (1, 0): (WALL_DOWN, WALL_UP),
    (0, -1): (WALL_LEFT, WALL_RIGHT),
    (0, 1): (WALL_RIGHT, WALL_LEFT),
}


class PrimGenerator(BaseGenerator):
    """Generates perfect mazes with randomized Prim's algorithm.

    Attributes:
        wall_status: uint8 array of shape (cell_rows, cell_cols, 5).
            Channel 0 is the visit flag, channels 1-4 are wall flags (1 = wall).
        memory: frontier list of (from_cell, to_cell) candidate edges.
    """

    algorithm_name = "prim"
    DEPTH = 5

    def __init__(self, rng=None):
        super().__init__(rng)
        self.wall_status = None

    def generate_maze(self, rows, cols, start_cell):
        cell_rows, cell_cols = cell_grid_shape(rows, cols)
        self.wall_status = np.ones((cell_rows, cell_cols, self.DEPTH), dtype=np.uint8)
        self.wall_status[:, :, VISITED] = 0

        sr, sc = start_cell
        self.wall_status[sr, sc, VISITED] = 1
        self.memory = []
        self._add_frontier(sr, sc, cell_rows, cell_cols)

        while self.memory:
            index = int(self.rng.integers(len(self.memory)))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            from_cell, to_cell = self.memory.pop()
            tr, tc = to_cell
            if self.wall_status[tr, tc, VISITED]:
                continue
            self._carve(from_cell, to_cell)
            self.wall_status[tr, tc, VISITED] = 1
            self._add_frontier(tr, tc, cell_rows, cell_cols)

        return self._to_maze_matrix(rows, cols, cell_rows, cell_cols)

    def _add_frontier(self, r, c, cell_rows, cell_cols):
        """Add edges from cell (r, c) to unvisited neighbouring cells."""
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and not self.wall_status[nr, nc, VISITED]:
                self.memory.append(((r, c), (nr, nc)))

    def _carve(self, from_cell, to_cell):
        """Remove the wall between two adjacent cells on both sides."""
        (fr, fc), (tr, tc) = from_cell, to_cell
        source_channel, target_channel = DIR_CHANNELS[(tr - fr, tc - fc)]
        self.wall_status[fr, fc, source_channel] = 0
        self.wall_status[tr, tc, target_channel] = 0

    def _to_maze_matrix(self, rows, cols, cell_rows, cell_cols):
        """Convert the cell wall-status grid into the standard maze matrix."""
        maze = np.ones((rows, cols), dtype=np.uint8)
        for cr in range(cell_rows):
            for cc in range(cell_cols):
                maze[2 * cr, 2 * cc] = 0
                if cc + 1 < cell_cols and not self.wall_status[cr, cc, WALL_RIGHT]:
                    maze[2 * cr, 2 * cc + 1] = 0
                if cr + 1 < cell_rows and not self.wall_status[cr, cc, WALL_DOWN]:
                    maze[2 * cr + 1, 2 * cc] = 0
        return maze
