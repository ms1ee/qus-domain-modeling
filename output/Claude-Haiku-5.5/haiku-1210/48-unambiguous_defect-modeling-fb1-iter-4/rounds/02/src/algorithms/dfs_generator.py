"""Depth-first (recursive backtracker) maze generation."""

from __future__ import annotations

import numpy as np

from algorithms.common import DIRECTIONS, PATH, WALL, resolve_generation_params


class DFSGenerator:
    """Generates perfect mazes with an iterative depth-first search.

    Attributes:
        maze_map: uint8 matrix of the maze (1 = wall, 0 = path).
        maze_state: uint8 matrix of cell visit status (1 = visited).
        memory: list of recorded DFS events ("visit" / "backtrack").
        start_point: matrix coordinates of the start cell.
    """

    algorithm_name = "dfs"

    def __init__(self) -> None:
        self.maze_map: np.ndarray | None = None
        self.maze_state: np.ndarray | None = None
        self.memory: list = []
        self.start_point: tuple[int, int] | None = None

    def generate(self, size, start_point=None, rng: np.random.Generator | None = None) -> np.ndarray:
        """Generate a maze of the requested size.

        Raises TypeError/ValueError for invalid size or start point.
        """
        matrix_size, cells, start_cell, start_matrix = resolve_generation_params(size, start_point)
        if rng is None:
            rng = np.random.default_rng()

        self.maze_map = np.full((matrix_size, matrix_size), WALL, dtype=np.uint8)
        self.maze_state = np.zeros((cells, cells), dtype=np.uint8)
        self.memory = []
        self.start_point = start_matrix

        self.maze_state[start_cell] = 1
        self.maze_map[start_matrix] = PATH
        stack = [start_cell]
        self.memory.append(("visit", start_cell))

        while stack:
            row, col = stack[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if 0 <= n_row < cells and 0 <= n_col < cells and self.maze_state[n_row, n_col] == 0:
                    options.append((n_row, n_col, d_row, d_col))
            if not options:
                stack.pop()
                self.memory.append(("backtrack", (row, col)))
                continue
            n_row, n_col, d_row, d_col = options[int(rng.integers(len(options)))]
            # Carve the wall between the two cells and the new cell itself.
            self.maze_map[2 * row + 1 + d_row, 2 * col + 1 + d_col] = PATH
            self.maze_map[2 * n_row + 1, 2 * n_col + 1] = PATH
            self.maze_state[n_row, n_col] = 1
            stack.append((n_row, n_col))
            self.memory.append(("visit", (n_row, n_col)))

        return self.maze_map.copy()
