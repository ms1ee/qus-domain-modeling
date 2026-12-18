"""Depth-first search (recursive backtracker) maze generator."""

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


class DFSGenerator:
    """Generate perfect mazes with an iterative DFS carving process.

    Attributes:
        maze_map: uint8 matrix of the maze (1 = wall, 0 = path).
        maze_state: uint8 matrix of logical cell visit status.
        memory: DFS stack of logical cells currently being expanded.
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.maze_map = None
        self.maze_state = None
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
        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)
        self.memory = [start_cell]
        self.maze_state[start_cell] = 1
        self.maze_map[cell_to_matrix(start_cell)] = 0

        while self.memory:
            row, col = self.memory[-1]
            unvisited = [
                nb for nb in cell_neighbors((row, col), cell_rows, cell_cols)
                if self.maze_state[nb] == 0
            ]
            if not unvisited:
                self.memory.pop()
                continue
            nxt = self.rng.choice(unvisited)
            cur_m = cell_to_matrix((row, col))
            nxt_m = cell_to_matrix(nxt)
            wall = ((cur_m[0] + nxt_m[0]) // 2, (cur_m[1] + nxt_m[1]) // 2)
            self.maze_map[wall] = 0
            self.maze_map[nxt_m] = 0
            self.maze_state[nxt] = 1
            self.memory.append(nxt)

        elapsed = time.perf_counter() - began
        return build_generation_result(self.maze_map, start_cell, cell_rows, cell_cols, elapsed)
