"""Prim's algorithm maze generation."""

from __future__ import annotations

import random
from typing import List, Sequence, Tuple

import numpy as np

from algorithms.common import STEPS_2


def generate_prim_maze(rows: int, cols: int, start_point: Sequence[int],
                       rng: random.Random) -> np.ndarray:
    """Generate a perfect maze with randomized Prim's algorithm.

    The memory list holds frontier walls as (wall_row, wall_col, cell_row, cell_col),
    where (cell_row, cell_col) is the unvisited cell behind the wall. A wall is
    chosen at random; if its far cell is still unvisited the wall is opened.
    The start point must already lie on the cell grid (even row and column).
    Returns a uint8 matrix where 0 is open and 1 is wall.
    """
    maze_map = np.ones((rows, cols), dtype=np.uint8)   # wall statuses (1 = wall)
    visited = np.zeros((rows, cols), dtype=bool)        # visit flags
    memory: List[Tuple[int, int, int, int]] = []

    def add_frontier(r: int, c: int) -> None:
        for dr, dc in STEPS_2:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[nr, nc]:
                memory.append((r + dr // 2, c + dc // 2, nr, nc))

    sr, sc = int(start_point[0]), int(start_point[1])
    maze_map[sr, sc] = 0
    visited[sr, sc] = True
    add_frontier(sr, sc)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        wr, wc, nr, nc = memory.pop()
        if visited[nr, nc]:
            continue
        maze_map[wr, wc] = 0
        maze_map[nr, nc] = 0
        visited[nr, nc] = True
        add_frontier(nr, nc)
    return maze_map
