"""Depth-first (recursive backtracker) maze generator."""

from __future__ import annotations

import random
import time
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


class DFSGenerator:
    """Generate perfect mazes with an iterative depth-first search.

    The cell lattice is anchored to the parity of the start point, so the
    requested start is always exactly a cell. With the default start [0, 0]
    cells sit at even matrix coordinates; odd coordinates hold passages.
    """

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = random.Random(seed)
        self.memory: List[Point] = []
        self.maze_map: Optional[np.ndarray] = None
        self.maze_state: Optional[List[List[bool]]] = None

    def generate(self, size, start_point=(0, 0)) -> dict:
        """Generate a maze of the given size starting from start_point.

        Returns a dict with maze_matrix (uint8, 0 = path, 1 = wall),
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

        self.maze_state = [[False] * n_cols for _ in range(n_rows)]
        self.maze_state[si][sj] = True
        self.memory = [(si, sj)]
        edges: List[Tuple[Point, Point]] = []

        while self.memory:
            i, j = self.memory[-1]
            options: List[Point] = []
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = i + d_row, j + d_col
                if (
                    0 <= n_row < n_rows
                    and 0 <= n_col < n_cols
                    and not self.maze_state[n_row][n_col]
                ):
                    options.append((n_row, n_col))
            if not options:
                self.memory.pop()
                continue
            n_row, n_col = self.rng.choice(options)
            self.maze_state[n_row][n_col] = True
            edges.append(((i, j), (n_row, n_col)))
            self.memory.append((n_row, n_col))

        self.maze_map = build_matrix(size, origin, n_rows, n_cols, edges, np.uint8)
        start_point_m = cell_to_matrix((si, sj), origin)
        end_point_m = farthest_node(grid_distances(self.maze_map, start_point_m))
        elapsed = time.perf_counter() - t0
        return {
            "maze_matrix": self.maze_map,
            "start_point": [int(start_point_m[0]), int(start_point_m[1])],
            "end_point": [int(end_point_m[0]), int(end_point_m[1])],
            "generation_time": elapsed,
        }
