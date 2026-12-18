"""Prim's algorithm maze generation with wall-status bookkeeping."""

import random
import time

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    check_point_in_bounds,
    farthest_node,
    generation_failure,
    lattice_shape,
    node_position,
    normalize_size,
    snap_start,
    to_point,
)
from models import Cell


class PrimGenerator:
    """Generate perfect mazes with randomised Prim's algorithm.

    Attributes:
        cells: 2D grid of Cell objects (visited flag and four walls).
        wall_status: bool array of shape (node_rows, node_cols, 5). Channel
            0 is the visited flag. Channels 1-4 are the top, right, bottom and
            left wall flags.
        memory: list of frontier walls (row, col, direction) that may open.
    """

    NODE_OFFSET = 1
    DEFAULT_START = (1, 1)
    MIN_SIZE = 3

    def __init__(self):
        self.cells = []
        self.wall_status = None
        self.memory = []
        self.generation_time = 0.0

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze.

        Returns:
            dict with keys success, error, maze_matrix (int32),
            start_point, end_point, generation_time.
        """
        try:
            rows, cols = normalize_size(size)
            if rows < self.MIN_SIZE or cols < self.MIN_SIZE:
                raise ValueError(
                    f"PRIM generation requires a size of at least "
                    f"{self.MIN_SIZE}x{self.MIN_SIZE}, got {rows}x{cols}"
                )
            start = to_point(
                list(self.DEFAULT_START) if start_point is None else start_point,
                "start_point",
            )
            check_point_in_bounds(start, rows, cols, "start_point")
        except (TypeError, ValueError) as exc:
            return generation_failure(str(exc))

        began = time.perf_counter()
        rng = random.Random(seed)
        offset = self.NODE_OFFSET
        node_rows, node_cols = lattice_shape(rows, cols, offset)
        start_i, start_j = snap_start(start, offset, node_rows, node_cols)

        self.cells = [
            [Cell(row=i, column=j) for j in range(node_cols)] for i in range(node_rows)
        ]
        self.memory = []
        self.cells[start_i][start_j].visited = True
        self._add_frontier(start_i, start_j, node_rows, node_cols)

        while self.memory:
            index = rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            i, j, direction = self.memory.pop()
            d_row, d_col = DIRECTIONS[direction]
            n_i, n_j = i + d_row, j + d_col
            if self.cells[n_i][n_j].visited:
                continue
            self.cells[i][j].walls[direction] = False
            self.cells[n_i][n_j].walls[(direction + 2) % 4] = False
            self.cells[n_i][n_j].visited = True
            self._add_frontier(n_i, n_j, node_rows, node_cols)

        maze = np.ones((rows, cols), dtype=np.int32)
        self.wall_status = np.zeros((node_rows, node_cols, 5), dtype=bool)
        for i in range(node_rows):
            for j in range(node_cols):
                cell = self.cells[i][j]
                row, col = node_position(i, j, offset)
                maze[row, col] = 0
                self.wall_status[i, j, 0] = cell.visited
                for direction in range(4):
                    self.wall_status[i, j, 1 + direction] = cell.walls[direction]
                if not cell.walls[1]:
                    maze[row, col + 1] = 0
                if not cell.walls[2]:
                    maze[row + 1, col] = 0

        end_i, end_j = farthest_node(start_i, start_j, node_rows, node_cols)
        self.generation_time = time.perf_counter() - began
        return {
            "success": True,
            "error": None,
            "maze_matrix": maze,
            "start_point": list(node_position(start_i, start_j, offset)),
            "end_point": list(node_position(end_i, end_j, offset)),
            "generation_time": self.generation_time,
        }

    def _add_frontier(self, i, j, node_rows, node_cols):
        """Record walls leaving node (i, j) toward unvisited neighbours."""
        for direction, (d_row, d_col) in enumerate(DIRECTIONS):
            n_i, n_j = i + d_row, j + d_col
            if (
                0 <= n_i < node_rows
                and 0 <= n_j < node_cols
                and not self.cells[n_i][n_j].visited
            ):
                self.memory.append((i, j, direction))
