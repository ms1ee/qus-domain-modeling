"""Prim's algorithm based maze generation."""

from typing import Optional, Tuple

import numpy as np

from algorithms.common import carve_between, carve_cell, new_maze
from config import DIRECTIONS


def generate_prim_maze(
    rows: int,
    cols: int,
    start_cell: Tuple[int, int] = (0, 0),
    rng: Optional[np.random.Generator] = None,
) -> np.ndarray:
    """Generate a perfect maze with randomised Prim's algorithm.

    Structures:
      * ``visited``: flat visit flags for every cell of the grid.
      * ``memory``: list of opened-wall candidates ``(from_r, from_c, to_r, to_c)``
        on the frontier. A random candidate is removed each step; if its target
        cell is still unvisited the wall is opened and the frontier is extended.
        This keeps the maze fully connected.

    Returns:
        uint8 matrix of shape (2*rows+1, 2*cols+1) with values 0 (open) and 1 (wall).
    """
    if rng is None:
        rng = np.random.default_rng()
    maze = new_maze(rows, cols)
    visited = np.zeros(rows * cols, dtype=bool)

    def index(r: int, c: int) -> int:
        return r * cols + c

    def add_frontier(r: int, c: int, memory_list: list) -> None:
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[index(nr, nc)]:
                memory_list.append((r, c, nr, nc))

    sr, sc = start_cell
    visited[index(sr, sc)] = True
    carve_cell(maze, sr, sc)
    memory = []
    add_frontier(sr, sc, memory)

    while memory:
        idx = int(rng.integers(len(memory)))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        r, c, nr, nc = memory.pop()
        if visited[index(nr, nc)]:
            continue
        visited[index(nr, nc)] = True
        carve_between(maze, r, c, nr, nc)
        add_frontier(nr, nc, memory)

    return maze
