"""Depth-first (recursive backtracker) maze generator on a cell lattice."""

import random
import time

import numpy as np

from config import PATH_VALUE, WALL_VALUE, DFS_MAZE_DTYPE, DEFAULT_DFS_START, DIRECTIONS
from algorithms._common import (
    normalize_size,
    normalize_point,
    snap_to_lattice,
    open_grid,
    farthest_cell,
)


class DFSMazeGenerator:
    """Generate perfect (acyclic, connected) mazes using DFS with backtracking.

    Lattice nodes sit at even row/column indices. Cells at odd positions are
    either passages (opened between two nodes) or walls.
    """

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate(self, size, start_point=None):
        """Generate a maze.

        Returns a dict with keys: maze_matrix (uint8, 0 = path, 1 = wall),
        start_point, end_point, generation_time (seconds), maze_state.
        """
        rows, cols = normalize_size(size)
        if start_point is None:
            start_point = DEFAULT_DFS_START
        start = snap_to_lattice(normalize_point(start_point, (rows, cols), "start_point"))

        began = time.perf_counter()
        maze_map = np.full((rows, cols), WALL_VALUE, dtype=DFS_MAZE_DTYPE)
        maze_state = np.zeros((rows, cols), dtype=np.uint8)  # 1 = visited

        maze_map[start] = PATH_VALUE
        maze_state[start] = 1
        memory = [start]  # DFS stack of visited lattice nodes

        while memory:
            r, c = memory[-1]
            candidates = []
            for d_row, d_col in DIRECTIONS:
                n_r, n_c = r + 2 * d_row, c + 2 * d_col
                if 0 <= n_r < rows and 0 <= n_c < cols and not maze_state[n_r, n_c]:
                    candidates.append((n_r, n_c, r + d_row, c + d_col))
            if candidates:
                n_r, n_c, w_r, w_c = self._rng.choice(candidates)
                maze_map[w_r, w_c] = PATH_VALUE
                maze_map[n_r, n_c] = PATH_VALUE
                maze_state[n_r, n_c] = 1
                memory.append((n_r, n_c))
            else:
                memory.pop()  # backtrack

        generation_time = time.perf_counter() - began
        end_node, _ = farthest_cell(open_grid(maze_map), start)
        return {
            "maze_matrix": maze_map,
            "start_point": [start[0], start[1]],
            "end_point": [end_node[0], end_node[1]],
            "generation_time": generation_time,
            "maze_state": maze_state,
        }
