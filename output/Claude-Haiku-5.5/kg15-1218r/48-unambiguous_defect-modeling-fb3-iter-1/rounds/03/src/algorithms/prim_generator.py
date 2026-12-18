"""Prim's algorithm maze generator."""

from __future__ import annotations

import random
import time

import numpy as np

from algorithms.grid_utils import (
    build_generation_result,
    cell_dims,
    cell_neighbors,
    cell_to_matrix,
    check_point,
)


class PrimGenerator:
    """Generate perfect mazes with randomised Prim's algorithm.

    Attributes:
        vector: list of five layers describing the maze state:
            [visit_flags, wall_status, frontier_flags, row_index, col_index].
        visit_flags: uint8 logical-cell visit flags.
        wall_status: uint8 matrix-shaped wall map (1 = wall, 0 = path).
        frontier_flags: uint8 logical cells currently on the frontier.
        memory: list of (visited_cell, candidate_cell) frontier edges.
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.vector = []
        self.visit_flags = None
        self.wall_status = None
        self.frontier_flags = None
        self.memory = []

    def generate(self, size, start_point=(0, 0)):
        """Generate a maze.

        Args:
            size: normalised (rows, cols) matrix size with odd dimensions.
            start_point: starting logical cell [row, col].

        Returns:
            dict with maze_matrix, generation_time, start_point, end_point.
        """
        rows, cols = size
        cell_rows, cell_cols = cell_dims(rows, cols)
        start_cell, errors = check_point(start_point, (cell_rows, cell_cols), "start_point")
        if errors:
            raise ValueError("; ".join(errors))

        began = time.perf_counter()
        self.visit_flags = np.zeros((cell_rows, cell_cols), dtype=np.uint8)
        self.wall_status = np.ones((rows, cols), dtype=np.uint8)
        self.frontier_flags = np.zeros((cell_rows, cell_cols), dtype=np.uint8)
        row_index, col_index = np.indices((cell_rows, cell_cols), dtype=np.int32)
        self.vector = [
            self.visit_flags,
            self.wall_status,
            self.frontier_flags,
            row_index,
            col_index,
        ]
        self.memory = []

        self._visit(start_cell, cell_rows, cell_cols)
        while self.memory:
            pick = self.rng.randrange(len(self.memory))
            self.memory[pick], self.memory[-1] = self.memory[-1], self.memory[pick]
            src, dst = self.memory.pop()
            if self.visit_flags[dst]:
                continue
            src_m = cell_to_matrix(src)
            dst_m = cell_to_matrix(dst)
            wall = ((src_m[0] + dst_m[0]) // 2, (src_m[1] + dst_m[1]) // 2)
            self.wall_status[wall] = 0
            self._visit(dst, cell_rows, cell_cols)

        elapsed = time.perf_counter() - began
        return build_generation_result(self.wall_status, start_cell, cell_rows, cell_cols, elapsed)

    def _visit(self, cell, cell_rows, cell_cols):
        """Mark a logical cell visited and add its frontier edges to memory."""
        self.visit_flags[cell] = 1
        self.frontier_flags[cell] = 0
        self.wall_status[cell_to_matrix(cell)] = 0
        for neighbour in cell_neighbors(cell, cell_rows, cell_cols):
            if not self.visit_flags[neighbour]:
                self.memory.append((cell, neighbour))
                self.frontier_flags[neighbour] = 1
