"""Depth-first (recursive backtracker) maze generation."""

import random
from typing import Tuple

import numpy as np

from algorithms.grid_utils import CELL_STEPS, prepare_grid


def generate_dfs_maze(rows: int, cols: int, start_point: Tuple[int, int], rng: random.Random) -> np.ndarray:
    """Generate a perfect maze using randomized depth-first search.

    The ``memory`` list acts as the DFS stack: from the current cell a random
    unvisited cell two steps away is chosen, the wall between them is opened,
    and the search backtracks when no unvisited neighbour remains.

    Returns:
        uint8 matrix with values 0 (path) and 1 (wall).
    """
    maze, start_cell = prepare_grid(rows, cols, start_point)
    visited = np.zeros((rows, cols), dtype=bool)
    visited[start_cell[0], start_cell[1]] = True
    memory = [start_cell]

    while memory:
        r, c = memory[-1]
        unvisited = []
        for dr, dc in CELL_STEPS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[nr, nc]:
                unvisited.append((nr, nc))
        if unvisited:
            nr, nc = rng.choice(unvisited)
            maze[(r + nr) // 2, (c + nc) // 2] = 0
            maze[nr, nc] = 0
            visited[nr, nc] = True
            memory.append((nr, nc))
        else:
            memory.pop()
    return maze
