"""Depth-first (recursive backtracker) maze generation.

The maze is built on a grid of ``size x size`` logical cells. The output
matrix has shape ``(2*size+1, 2*size+1)``: cells sit at odd indices and walls
between cells sit at the even indices. Carving starts at the requested cell
and repeatedly moves to a random unvisited neighbour, backtracking via an
explicit ``memory`` stack when no neighbour remains. The result is a spanning
tree, hence acyclic and connected.
"""

from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Tuple

import numpy as np

from algorithms.common import DIRECTIONS
from config import PATH, WALL


def generate_dfs_maze(
    size: int, start_cell: Tuple[int, int], rng: random.Random
) -> Dict[str, Any]:
    """Generate a perfect maze using DFS.

    Args:
        size: number of logical cells per side (>= 1).
        start_cell: starting cell ``(row, column)`` in cell coordinates.
        rng: random number generator used for neighbour selection.

    Returns:
        dict with ``maze_matrix`` (uint8), ``generation_time`` (seconds),
        ``memory`` (cells in carving order) and ``max_stack_depth``.
    """
    started = time.perf_counter()
    n = size
    start_row, start_col = start_cell

    # maze_map: the actual maze shape; maze_state: visit status per cell.
    maze_map = np.full((2 * n + 1, 2 * n + 1), WALL, dtype=np.uint8)
    maze_state = np.zeros((n, n), dtype=bool)

    memory: List[Tuple[int, int]] = []  # DFS stack
    carve_order: List[Tuple[int, int]] = [(start_row, start_col)]
    max_depth = 1

    maze_state[start_row, start_col] = True
    maze_map[2 * start_row + 1, 2 * start_col + 1] = PATH
    memory.append((start_row, start_col))

    while memory:
        row, col = memory[-1]
        options = []
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < n and 0 <= n_col < n and not maze_state[n_row, n_col]:
                options.append((n_row, n_col, d_row, d_col))
        if not options:
            memory.pop()  # backtrack
            continue

        n_row, n_col, d_row, d_col = rng.choice(options)
        # Open the wall between the current cell and the chosen neighbour.
        maze_map[2 * row + 1 + d_row, 2 * col + 1 + d_col] = PATH
        maze_map[2 * n_row + 1, 2 * n_col + 1] = PATH
        maze_state[n_row, n_col] = True
        memory.append((n_row, n_col))
        carve_order.append((n_row, n_col))
        max_depth = max(max_depth, len(memory))

    elapsed = time.perf_counter() - started
    return {
        "maze_matrix": maze_map,
        "generation_time": elapsed,
        "memory": carve_order,
        "max_stack_depth": max_depth,
    }
