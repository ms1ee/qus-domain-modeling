"""Depth-first (recursive backtracker) maze generation."""

import random

import numpy as np

NEIGHBOR_STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class DFSGenerator:
    """Generates a perfect maze using randomized depth-first search.

    The maze is a matrix of shape (2*cell_rows-1, 2*cell_cols-1). Cells sit at
    even coordinates; odd coordinates are walls or passages between cells.
    1 = wall, 0 = path.
    """

    algorithm_name = "dfs"

    def __init__(self, cell_rows, cell_cols, rng=None):
        if cell_rows < 1 or cell_cols < 1:
            raise ValueError("cell_rows and cell_cols must be at least 1")
        self.cell_rows = cell_rows
        self.cell_cols = cell_cols
        # maze_map: the maze shape (1 = wall, 0 = path)
        self.maze_map = np.ones((2 * cell_rows - 1, 2 * cell_cols - 1), dtype=np.uint8)
        # maze_state: visit status of each cell (0 = unvisited, 1 = visited)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)
        # memory: DFS stack of visited cells still being expanded
        self.memory = []
        self._rng = rng if rng is not None else random.Random()

    def generate(self, start_cell=(0, 0)):
        """Carve the maze starting from start_cell (cell coordinates)."""
        sr, sc = int(start_cell[0]), int(start_cell[1])
        if not (0 <= sr < self.cell_rows and 0 <= sc < self.cell_cols):
            raise ValueError("start_cell is out of bounds")

        self.memory = [(sr, sc)]
        self.maze_state[sr, sc] = 1
        self.maze_map[2 * sr, 2 * sc] = 0

        while self.memory:
            r, c = self.memory[-1]
            options = []
            for dr, dc in NEIGHBOR_STEPS:
                nr, nc = r + dr, c + dc
                if (0 <= nr < self.cell_rows and 0 <= nc < self.cell_cols
                        and self.maze_state[nr, nc] == 0):
                    options.append((nr, nc))
            if not options:
                self.memory.pop()
                continue
            nr, nc = self._rng.choice(options)
            self.maze_state[nr, nc] = 1
            # carve the wall between the two cells, then the neighbour cell
            self.maze_map[r + nr, c + nc] = 0
            self.maze_map[2 * nr, 2 * nc] = 0
            self.memory.append((nr, nc))

        return self.maze_map
