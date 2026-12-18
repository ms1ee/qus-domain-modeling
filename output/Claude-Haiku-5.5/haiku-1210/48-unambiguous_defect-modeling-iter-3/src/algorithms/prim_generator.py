"""Prim's algorithm maze generation."""

import time

import numpy as np

from algorithms.common import cell_to_matrix, parse_cell_start, validate_size

DEPTH = 5           # channel 0: visit flag; channels 1..4: wall status N, S, W, E
VISIT = 0
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))   # N, S, W, E
OPPOSITE = (1, 0, 3, 2)
NORTH_CH, SOUTH_CH, WEST_CH, EAST_CH = 1, 2, 3, 4


class PrimGenerator:
    """Generate perfect mazes with Prim's randomized minimum spanning tree.

    Attributes:
        cell_info: bool array (n, n, 5) holding visit flags and wall statuses.
        wall_status: view of the wall channels, shape (n, n, 4), True = wall.
        visit_flags: bool array (n, n), True = cell visited.
        memory: list of carved passages as ((r, c), (r2, c2)).
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else np.random.default_rng()
        self.cell_info = None
        self.memory = []

    @property
    def wall_status(self):
        """Wall status channels of the cell grid."""
        return None if self.cell_info is None else self.cell_info[:, :, 1:]

    @property
    def visit_flags(self):
        """Visit flags of the cell grid."""
        return None if self.cell_info is None else self.cell_info[:, :, VISIT]

    def generate(self, size, start_point=(0, 0)):
        """Generate a maze.

        Args:
            size: number of cells per side (maze matrix is (2*size+1) square).
            start_point: starting cell [row, col] in cell coordinates.

        Returns:
            dict with maze_matrix, start_point, end_point, generation_time.
        """
        n = validate_size(size)
        start_cell = parse_cell_start(start_point, n)
        t0 = time.perf_counter()

        self.cell_info = np.zeros((n, n, DEPTH), dtype=bool)
        self.cell_info[:, :, 1:] = True
        self.memory = []
        frontier = []

        def mark(cell):
            self.cell_info[cell[0], cell[1], VISIT] = True
            for d, (d_row, d_col) in enumerate(DIRECTIONS):
                n_row, n_col = cell[0] + d_row, cell[1] + d_col
                if 0 <= n_row < n and 0 <= n_col < n and not self.cell_info[n_row, n_col, VISIT]:
                    frontier.append((cell, d))

        mark(start_cell)
        while frontier:
            idx = int(self.rng.integers(len(frontier)))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            cell, d = frontier.pop()
            n_row = cell[0] + DIRECTIONS[d][0]
            n_col = cell[1] + DIRECTIONS[d][1]
            if self.cell_info[n_row, n_col, VISIT]:
                continue
            self.cell_info[cell[0], cell[1], 1 + d] = False
            self.cell_info[n_row, n_col, 1 + OPPOSITE[d]] = False
            self.memory.append((cell, (n_row, n_col)))
            mark((n_row, n_col))

        maze = self._wall_status_to_matrix(n)
        elapsed = time.perf_counter() - t0
        start_matrix = cell_to_matrix(start_cell)
        end_matrix = cell_to_matrix((n - 1, n - 1))
        return {
            "maze_matrix": maze,
            "start_point": [int(start_matrix[0]), int(start_matrix[1])],
            "end_point": [int(end_matrix[0]), int(end_matrix[1])],
            "generation_time": float(elapsed),
        }

    def _wall_status_to_matrix(self, n):
        """Convert the wall status grid into a standard uint8 maze matrix."""
        maze = np.ones((2 * n + 1, 2 * n + 1), dtype=np.uint8)
        for r in range(n):
            for c in range(n):
                maze[2 * r + 1, 2 * c + 1] = 0
                if not self.cell_info[r, c, EAST_CH]:
                    maze[2 * r + 1, 2 * c + 2] = 0
                if not self.cell_info[r, c, SOUTH_CH]:
                    maze[2 * r + 2, 2 * c + 1] = 0
        return maze
