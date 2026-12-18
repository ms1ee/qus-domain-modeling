"""Depth-first search (recursive backtracker) maze generation.

The generator keeps two matrices:
    maze_map   - the maze itself (1 = wall, 0 = path), shape (rows, cols)
    maze_state - visit status of each cell, shape (cell_rows, cell_cols)
and a ``memory`` stack recording the DFS states (the chain of cells being
expanded). Neighbours are chosen at random among unvisited cells.
"""

import random
import time
from typing import Any, Dict, Optional, Sequence

import numpy as np

from algorithms.grid_utils import (
    DIRECTIONS,
    farthest_open_cell,
    normalize_point,
    normalize_size,
    snap_to_cell,
)
from config import DEFAULT_START_POINT, PATH, WALL


class DFSGenerator:
    """Generate perfect mazes with an iterative depth-first search."""

    algorithm_name = "dfs"

    def generate(self, size, start_point: Sequence[int] = DEFAULT_START_POINT,
                 rng: Optional[random.Random] = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            size: Maze dimensions, an int or (rows, cols).
            start_point: [row, column] start coordinate (default [0, 0]).
                Coordinates that fall on wall positions are snapped to the
                nearest cell position.
            rng: Optional random generator for reproducibility.

        Returns:
            Dict with keys maze_matrix (uint8 ndarray of 0/1), start_point,
            end_point, generation_time (seconds), memory_peak and algorithm.

        Raises:
            ValueError: If size or start_point is invalid.
        """
        rng = rng if rng is not None else random.Random()
        rows, cols = normalize_size(size)
        start = snap_to_cell(normalize_point(start_point, (rows, cols)))

        began = time.perf_counter()
        cell_rows, cell_cols = rows // 2, cols // 2
        maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
        maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

        s_i, s_j = (start[0] - 1) // 2, (start[1] - 1) // 2
        maze_state[s_i, s_j] = 1
        maze_map[start[0], start[1]] = PATH
        memory = [(s_i, s_j)]
        memory_peak = 1

        while memory:
            c_i, c_j = memory[-1]
            options = []
            for d_i, d_j in DIRECTIONS:
                n_i, n_j = c_i + d_i, c_j + d_j
                if 0 <= n_i < cell_rows and 0 <= n_j < cell_cols and maze_state[n_i, n_j] == 0:
                    options.append((n_i, n_j))
            if not options:
                memory.pop()
                continue
            n_i, n_j = rng.choice(options)
            # Carve the wall between the two cells and the neighbour cell.
            maze_map[c_i + n_i + 1, c_j + n_j + 1] = PATH
            maze_map[2 * n_i + 1, 2 * n_j + 1] = PATH
            maze_state[n_i, n_j] = 1
            memory.append((n_i, n_j))
            memory_peak = max(memory_peak, len(memory))

        elapsed = time.perf_counter() - began
        end = farthest_open_cell(maze_map, start)
        return {
            "maze_matrix": maze_map,
            "start_point": [int(start[0]), int(start[1])],
            "end_point": end,
            "generation_time": elapsed,
            "memory_peak": memory_peak,
            "algorithm": self.algorithm_name,
        }
