"""Prim's algorithm maze generation.

A vector of cell visit flags and wall states is maintained along with a
frontier of candidate walls. Walls are picked at random; a wall is opened only
when it leads to an unvisited cell, which keeps the maze connected. The
``memory`` list records every opened wall.
"""
from __future__ import annotations

import random
from typing import List, Tuple

import numpy as np

from utils.grid import CELL_OFFSETS, Coord


def generate_prim_maze(rows: int, cols: int, start: Coord, rng: random.Random) -> np.ndarray:
    """Generate a perfect maze with Prim's algorithm starting at ``start``.

    Args:
        rows: Number of maze rows.
        cols: Number of maze columns.
        start: Starting cell (row, col), both coordinates even.
        rng: Random number generator used to pick frontier walls.

    Returns:
        A uint8 numpy array of shape (rows, cols) with values 0 and 1.
    """
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    visited = np.zeros((rows, cols), dtype=bool)
    memory: List[Tuple[int, int]] = []  # opened walls
    frontier: List[Tuple[int, int, int, int]] = []  # (wall_r, wall_c, cell_r, cell_c)

    def add_frontier(r: int, c: int) -> None:
        for dr, dc in CELL_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[nr, nc]:
                frontier.append((r + dr // 2, c + dc // 2, nr, nc))

    visited[start] = True
    maze_map[start] = 0
    add_frontier(start[0], start[1])

    while frontier:
        idx = rng.randrange(len(frontier))
        frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
        wr, wc, nr, nc = frontier.pop()
        if visited[nr, nc]:
            continue
        maze_map[wr, wc] = 0
        maze_map[nr, nc] = 0
        visited[nr, nc] = True
        memory.append((wr, wc))
        add_frontier(nr, nc)
    return maze_map
