"""Prim-style randomized maze generation."""

from __future__ import annotations

import numpy as np

from algorithms.common import DIRECTIONS, PATH, WALL, resolve_generation_params


class PrimGenerator:
    """Generates perfect mazes with a randomized Prim's algorithm.

    The cell state is stored as a depth-5 vector per cell:
        channel 0: visit flag
        channels 1..4: wall status towards up, down, left, right
    Attributes ``visit_flags`` and ``wall_status`` are views onto that vector.
    """

    algorithm_name = "prim"

    def __init__(self) -> None:
        self.cell_vector: np.ndarray | None = None
        self.visit_flags: np.ndarray | None = None
        self.wall_status: np.ndarray | None = None
        self.memory: list = []
        self.start_point: tuple[int, int] | None = None

    def generate(self, size, start_point=None, rng: np.random.Generator | None = None) -> np.ndarray:
        """Generate a maze of the requested size.

        Raises TypeError/ValueError for invalid size or start point.
        """
        matrix_size, cells, start_cell, start_matrix = resolve_generation_params(size, start_point)
        if rng is None:
            rng = np.random.default_rng()

        self.cell_vector = np.zeros((cells, cells, 5), dtype=bool)
        self.cell_vector[:, :, 1:] = True  # all walls present initially
        self.visit_flags = self.cell_vector[:, :, 0]
        self.wall_status = self.cell_vector[:, :, 1:]
        self.memory = []
        self.start_point = start_matrix

        self.visit_flags[start_cell] = True
        self.memory.append(("visit", start_cell))
        frontier: list = []
        self._add_frontier(start_cell, frontier, cells)

        while frontier:
            index = int(rng.integers(len(frontier)))
            frontier[index], frontier[-1] = frontier[-1], frontier[index]
            cell, direction = frontier.pop()
            d_row, d_col = DIRECTIONS[direction]
            n_row, n_col = cell[0] + d_row, cell[1] + d_col
            if not (0 <= n_row < cells and 0 <= n_col < cells):
                continue
            if self.visit_flags[n_row, n_col]:
                continue
            self.wall_status[cell[0], cell[1], direction] = False
            self.wall_status[n_row, n_col, direction ^ 1] = False
            self.visit_flags[n_row, n_col] = True
            self.memory.append(("visit", (n_row, n_col)))
            self._add_frontier((n_row, n_col), frontier, cells)

        return self._to_maze_matrix(matrix_size, cells)

    def _add_frontier(self, cell: tuple[int, int], frontier: list, cells: int) -> None:
        """Add candidate edges leaving ``cell`` to the frontier."""
        for direction, (d_row, d_col) in enumerate(DIRECTIONS):
            n_row, n_col = cell[0] + d_row, cell[1] + d_col
            if 0 <= n_row < cells and 0 <= n_col < cells and not self.visit_flags[n_row, n_col]:
                frontier.append((cell, direction))

    def _to_maze_matrix(self, matrix_size: int, cells: int) -> np.ndarray:
        """Convert the cell wall-status vector into a standard 0/1 maze matrix."""
        maze = np.full((matrix_size, matrix_size), WALL, dtype=np.uint8)
        for row in range(cells):
            for col in range(cells):
                maze[2 * row + 1, 2 * col + 1] = PATH
                for direction, (d_row, d_col) in enumerate(DIRECTIONS):
                    if not self.wall_status[row, col, direction]:
                        maze[2 * row + 1 + d_row, 2 * col + 1 + d_col] = PATH
        return maze
