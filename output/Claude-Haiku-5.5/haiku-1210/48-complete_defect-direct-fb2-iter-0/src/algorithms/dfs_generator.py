"""Depth-first (recursive backtracker) maze generation.

The maze is built on a cell lattice of even coordinates. ``maze_map`` stores the
maze (1 = wall, 0 = open) and ``maze_state`` stores the visit status of each
lattice cell. The ``memory`` list holds the DFS stack of visited cells.
"""
from __future__ import annotations

import random
from typing import List, Tuple

import numpy as np

from utils.grid import CELL_OFFSETS, Coord


def generate_dfs_maze(rows: int, cols: int, start: Coord, rng: random.Random) -> np.ndarray:
    """Generate a perfect maze with DFS starting at ``start`` (an even-indexed cell).

    Args:
        rows: Number of maze rows.
        cols: Number of maze columns.
        start: Starting cell (row, col), both coordinates even.
        rng: Random number generator used to pick unvisited neighbours.

    Returns:
        A uint8 numpy array of shape (rows, cols) with values 0 and 1.
    """
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=bool)
    memory: List[Coord] = [start]
    maze_state[start] = True
    maze_map[start] = 0

    while memory:
        r, c = memory[-1]
        options: List[Coord] = []
        for dr, dc in CELL_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not maze_state[nr, nc]:
                options.append((nr, nc))
        if not options:
            memory.pop()
            continue
        nr, nc = rng.choice(options)
        maze_map[(r + nr) // 2, (c + nc) // 2] = 0
        maze_map[nr, nc] = 0
        maze_state[nr, nc] = True
        memory.append((nr, nc))
    return maze_map
