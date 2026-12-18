"""Prim's algorithm maze generator using a wall-status cell grid."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import (
    Point,
    build_matrix,
    cell_index_of,
    cell_to_matrix,
    farthest_node,
    grid_distances,
    lattice_count,
    validate_generation_start,
    validate_size,
)

DIRECTIONS: Tuple[Point, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class Cell:
    """A maze cell with a visit flag and the status of its four walls."""

    row: int
    col: int
    is_visited: bool = False
    wall_top: bool = True
    wall_bottom: bool = True
    wall_left: bool = True
    wall_right: bool = True


class PrimGenerator:
    """Generate perfect mazes with randomized Prim's algorithm.

    The cell lattice is anchored to the parity of the start point, so the
    requested start is always exactly a cell. With the default start [1, 1]
    cells sit at odd matrix coordinates.
    """

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = random.Random(seed)
        self.memory: List[Tuple[Point, Point]] = []
        self.cells: List[List[Cell]] = []
        self.maze_map: Optional[np.ndarray] = None

    def generate(self, size, start_point=(1, 1)) -> dict:
        """Generate a maze of the given size starting from start_point.

        Returns a dict with maze_matrix (int32, 0 = path, 1 = wall),
        start_point, end_point (matrix coordinates) and generation_time.
        """
        t0 = time.perf_counter()
        size = validate_size(size)
        start = validate_generation_start(start_point, size)

        origin: Point = (start[0] % 2, start[1] % 2)
        n_rows = lattice_count(size, origin[0])
        n_cols = lattice_count(size, origin[1])
        si = cell_index_of(start[0], origin[0], n_rows)
        sj = cell_index_of(start[1], origin[1], n_cols)

        self.cells = [[Cell(row=i, col=j) for j in range(n_cols)] for i in range(n_rows)]
        self.memory = []
        frontier: List[Tuple[Point, Point]] = []
        self._visit(si, sj, frontier)

        while frontier:
            k = self.rng.randrange(len(frontier))
            frontier[k], frontier[-1] = frontier[-1], frontier[k]
            cell_a, cell_b = frontier.pop()
            if self.cells[cell_b[0]][cell_b[1]].is_visited:
                continue
            self._open_wall(cell_a, cell_b)
            self.memory.append((cell_a, cell_b))
            self._visit(cell_b[0], cell_b[1], frontier)

        edges = self._open_edges(n_rows, n_cols)
        self.maze_map = build_matrix(size, origin, n_rows, n_cols, edges, np.int32)
        start_point_m = cell_to_matrix((si, sj), origin)
        end_point_m = farthest_node(grid_distances(self.maze_map, start_point_m))
        elapsed = time.perf_counter() - t0
        return {
            "maze_matrix": self.maze_map,
            "start_point": [int(start_point_m[0]), int(start_point_m[1])],
            "end_point": [int(end_point_m[0]), int(end_point_m[1])],
            "generation_time": elapsed,
        }

    def _visit(self, row: int, col: int, frontier: List[Tuple[Point, Point]]) -> None:
        """Mark a cell visited and add its walls leading to unvisited cells."""
        n_rows = len(self.cells)
        n_cols = len(self.cells[0])
        self.cells[row][col].is_visited = True
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if (
                0 <= n_row < n_rows
                and 0 <= n_col < n_cols
                and not self.cells[n_row][n_col].is_visited
            ):
                frontier.append(((row, col), (n_row, n_col)))

    def _open_wall(self, cell_a: Point, cell_b: Point) -> None:
        """Open the wall between two adjacent cells."""
        a_cell = self.cells[cell_a[0]][cell_a[1]]
        b_cell = self.cells[cell_b[0]][cell_b[1]]
        if cell_b[0] == cell_a[0] - 1:
            a_cell.wall_top = False
            b_cell.wall_bottom = False
        elif cell_b[0] == cell_a[0] + 1:
            a_cell.wall_bottom = False
            b_cell.wall_top = False
        elif cell_b[1] == cell_a[1] - 1:
            a_cell.wall_left = False
            b_cell.wall_right = False
        else:
            a_cell.wall_right = False
            b_cell.wall_left = False

    def _open_edges(self, n_rows: int, n_cols: int) -> List[Tuple[Point, Point]]:
        """Derive the set of open cell-to-cell edges from the wall flags."""
        edges: List[Tuple[Point, Point]] = []
        for i in range(n_rows):
            for j in range(n_cols):
                cell = self.cells[i][j]
                if not cell.wall_right and j + 1 < n_cols:
                    edges.append(((i, j), (i, j + 1)))
                if not cell.wall_bottom and i + 1 < n_rows:
                    edges.append(((i, j), (i + 1, j)))
        return edges
