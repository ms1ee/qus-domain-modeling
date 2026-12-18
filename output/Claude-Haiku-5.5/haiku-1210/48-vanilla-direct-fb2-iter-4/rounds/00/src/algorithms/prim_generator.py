"""Randomised Prim maze generator with a depth-5 cell state vector."""

import random
import time

import numpy as np

from config import DIRECTIONS
from algorithms.base import (
    finalize_generated_maze,
    normalize_generation_start,
    normalize_size,
)

# Index of the opposite direction for each entry of DIRECTIONS (N<->S, W<->E)
_OPPOSITE = (1, 0, 3, 2)


def _add_frontier(memory, cell_rows, cell_cols, cell_row, cell_col):
    """Record every wall leaving a cell as a candidate opening (memory)."""
    for direction, (d_row, d_col) in enumerate(DIRECTIONS):
        n_row = cell_row + d_row
        n_col = cell_col + d_col
        if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols:
            memory.append((cell_row, cell_col, direction))


class PrimGenerator:
    """Generate a perfect maze with randomised Prim's algorithm.

    Each cell has a vector of depth 5:
        [visited, wall_north, wall_south, wall_west, wall_east]
    Wall flags are 1 when the wall is present. ``memory`` records the
    frontier walls (opened candidates). A random frontier wall is chosen;
    if it leads to an unvisited cell, the wall is opened and the new cell
    contributes its own frontier walls. Finally the wall status matrix is
    converted into the standard 0/1 maze matrix.
    """

    ALGORITHM = "prim"

    def generate(self, size, start_point=None, rng=None):
        """Generate a maze.

        Args:
            size: int or (rows, cols); normalised to odd dimensions >= 3.
            start_point: [row, col] start coordinate (default [0, 0]).
            rng: optional random.Random instance for reproducibility.

        Returns:
            dict with maze_matrix (uint8 ndarray), start_point, end_point,
            generation_time, size and algorithm.

        Raises:
            ValueError: for invalid size or start point.
        """
        rng = rng if rng is not None else random.Random()
        rows, cols = normalize_size(size)
        start = normalize_generation_start(start_point, rows, cols)

        began = time.perf_counter()
        cell_rows = (rows + 1) // 2
        cell_cols = (cols + 1) // 2

        cell_state = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
        cell_state[:, :, 1:] = 1  # all walls present initially

        start_ci = start[0] // 2
        start_cj = start[1] // 2
        cell_state[start_ci, start_cj, 0] = 1
        memory = []
        _add_frontier(memory, cell_rows, cell_cols, start_ci, start_cj)

        while memory:
            index = rng.randrange(len(memory))
            memory[index], memory[-1] = memory[-1], memory[index]
            cell_row, cell_col, direction = memory.pop()
            d_row, d_col = DIRECTIONS[direction]
            n_row = cell_row + d_row
            n_col = cell_col + d_col
            if not (0 <= n_row < cell_rows and 0 <= n_col < cell_cols):
                continue
            if cell_state[n_row, n_col, 0]:
                continue
            # Open the wall and visit the new cell
            cell_state[cell_row, cell_col, 1 + direction] = 0
            cell_state[n_row, n_col, 1 + _OPPOSITE[direction]] = 0
            cell_state[n_row, n_col, 0] = 1
            _add_frontier(memory, cell_rows, cell_cols, n_row, n_col)

        maze = self._state_to_maze(cell_state, rows, cols)
        elapsed = time.perf_counter() - began

        result = finalize_generated_maze(maze, start)
        result.update({
            "generation_time": elapsed,
            "size": [rows, cols],
            "algorithm": self.ALGORITHM,
        })
        return result

    @staticmethod
    def _state_to_maze(cell_state, rows, cols):
        """Convert the cell wall-status matrix into a standard 0/1 maze."""
        maze = np.ones((rows, cols), dtype=np.uint8)
        cell_rows, cell_cols = cell_state.shape[0], cell_state.shape[1]
        for ci in range(cell_rows):
            for cj in range(cell_cols):
                row = 2 * ci
                col = 2 * cj
                maze[row, col] = 0
                for direction, (d_row, d_col) in enumerate(DIRECTIONS):
                    if cell_state[ci, cj, 1 + direction] == 0:
                        maze[row + d_row, col + d_col] = 0
        return maze
