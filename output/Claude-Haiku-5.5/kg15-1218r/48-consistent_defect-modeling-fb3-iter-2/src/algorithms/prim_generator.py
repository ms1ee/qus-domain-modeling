"""Randomized Prim maze generator.

Nodes sit at odd row/column indices strictly inside the border. Each node
has a state vector of depth 5: [visited flag, up wall, down wall, left wall,
right wall]; wall values are 1 when closed and 0 when open. The wall-state
matrix is converted to the standard 0/1 maze at the end.
"""

import random

import numpy as np

from algorithms.grid_utils import check_in_bounds, parse_point, parse_size, snap_to_node

VISITED = 0
WALL_UP = 1
WALL_DOWN = 2
WALL_LEFT = 3
WALL_RIGHT = 4

# (d_row, d_col, wall index on this node, wall index on neighbour)
_DIRS = (
    (-1, 0, WALL_UP, WALL_DOWN),
    (1, 0, WALL_DOWN, WALL_UP),
    (0, -1, WALL_LEFT, WALL_RIGHT),
    (0, 1, WALL_RIGHT, WALL_LEFT),
)


class PrimGenerator:
    """Generate perfect mazes with randomized Prim's algorithm.

    Attributes:
        wall_state_vector (numpy.ndarray): uint8 array of shape (rows, cols, 5).
        memory (list): opened walls, each as ((r1, c1), (r2, c2)).
        frontier (list): candidate walls (row, col, direction index).
        start (tuple): snapped starting node.
    """

    def __init__(self, size, start_point=(1, 1), rng=None):
        rows, cols = parse_size(size)
        start = parse_point(start_point, "start_point")
        check_in_bounds(start, (rows, cols), "start_point")
        self.shape = (rows, cols)
        self.start = snap_to_node(start, self.shape, 1)
        self.rng = rng if rng is not None else random.Random()
        self.wall_state_vector = np.ones((rows, cols, 5), dtype=np.uint8)
        self.wall_state_vector[:, :, VISITED] = 0
        self.memory = []
        self.frontier = []

    def _is_node(self, row, col):
        rows, cols = self.shape
        return (
            1 <= row <= rows - 2
            and 1 <= col <= cols - 2
            and row % 2 == 1
            and col % 2 == 1
        )

    def _visit(self, row, col):
        self.wall_state_vector[row, col, VISITED] = 1
        for d_idx, (d_row, d_col, _, _) in enumerate(_DIRS):
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if self._is_node(n_row, n_col) and not self.wall_state_vector[n_row, n_col, VISITED]:
                self.frontier.append((row, col, d_idx))

    def generate(self):
        """Run Prim's algorithm and return a standard int32 0/1 maze."""
        self.memory = []
        self.frontier = []
        self._visit(*self.start)
        while self.frontier:
            idx = self.rng.randrange(len(self.frontier))
            self.frontier[idx], self.frontier[-1] = self.frontier[-1], self.frontier[idx]
            row, col, d_idx = self.frontier.pop()
            d_row, d_col, wall, opposite = _DIRS[d_idx]
            n_row, n_col = row + 2 * d_row, col + 2 * d_col
            if self.wall_state_vector[n_row, n_col, VISITED]:
                continue
            self.wall_state_vector[row, col, wall] = 0
            self.wall_state_vector[n_row, n_col, opposite] = 0
            self.memory.append(((row, col), (n_row, n_col)))
            self._visit(n_row, n_col)
        return self.to_maze()

    def to_maze(self):
        """Convert the wall-state matrix into a standard int32 0/1 maze."""
        rows, cols = self.shape
        maze = np.ones((rows, cols), dtype=np.int32)
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if not self.wall_state_vector[row, col, VISITED]:
                    continue
                maze[row, col] = 0
                for d_row, d_col, wall, _ in _DIRS:
                    if self.wall_state_vector[row, col, wall] == 0:
                        maze[row + d_row, col + d_col] = 0
                        maze[row + 2 * d_row, col + 2 * d_col] = 0
        return maze
