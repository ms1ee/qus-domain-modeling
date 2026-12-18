"""Depth-first (recursive backtracker) maze generation."""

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


class DFSGenerator:
    """Generate acyclic, fully connected mazes with an iterative DFS.

    Attributes:
        maze_map: uint8 maze matrix (0 path, 1 wall).
        maze_state: visit status of each lattice node.
        memory: DFS stack of lattice nodes (the recorded states).
    """

    NODE_OFFSET = 0
    DEFAULT_START = (0, 0)

    def __init__(self):
        self.maze_map = None
        self.maze_state = None
        self.memory = []
        self.generation_time = 0.0

    def generate(self, size, start_point=None, seed=None):
        """Generate a maze.

        Returns:
            dict with keys success, error, maze_matrix (uint8),
            start_point, end_point, generation_time.
        """
        try:
            rows, cols = normalize_size(size)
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

        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((node_rows, node_cols), dtype=np.uint8)
        self.memory = []
        self._visit(start_i, start_j, offset)
        self.memory.append((start_i, start_j))

        while self.memory:
            i, j = self.memory[-1]
            options = []
            for d_row, d_col in DIRECTIONS:
                n_i, n_j = i + d_row, j + d_col
                if (
                    0 <= n_i < node_rows
                    and 0 <= n_j < node_cols
                    and not self.maze_state[n_i, n_j]
                ):
                    options.append((d_row, d_col, n_i, n_j))
            if not options:
                self.memory.pop()
                continue
            d_row, d_col, n_i, n_j = rng.choice(options)
            row, col = node_position(i, j, offset)
            self.maze_map[row + d_row, col + d_col] = 0
            self._visit(n_i, n_j, offset)
            self.memory.append((n_i, n_j))

        end_i, end_j = farthest_node(start_i, start_j, node_rows, node_cols)
        self.generation_time = time.perf_counter() - began
        start_out = list(node_position(start_i, start_j, offset))
        end_out = list(node_position(end_i, end_j, offset))
        return {
            "success": True,
            "error": None,
            "maze_matrix": self.maze_map,
            "start_point": start_out,
            "end_point": end_out,
            "generation_time": self.generation_time,
        }

    def _visit(self, i, j, offset):
        """Mark lattice node (i, j) as visited and open its matrix cell."""
        self.maze_state[i, j] = 1
        row, col = node_position(i, j, offset)
        self.maze_map[row, col] = 0
