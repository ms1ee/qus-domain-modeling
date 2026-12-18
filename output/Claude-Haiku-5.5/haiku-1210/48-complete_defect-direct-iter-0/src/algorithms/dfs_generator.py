"""Depth-first (recursive backtracker) maze generation."""

from typing import Optional, Tuple

import numpy as np

from algorithms.common import carve_between, carve_cell, new_maze
from config import DIRECTIONS


def generate_dfs_maze(
    rows: int,
    cols: int,
    start_cell: Tuple[int, int] = (0, 0),
    rng: Optional[np.random.Generator] = None,
) -> np.ndarray:
    """Generate a perfect maze with iterative DFS.

    Two working structures are kept:
      * ``maze_state``: boolean visit status for each cell of the grid.
      * ``memory``: stack of DFS states; from the top cell a random unvisited
        neighbour is chosen for expansion, and the cell is popped when it has
        no unvisited neighbours left (backtracking).

    Returns:
        uint8 matrix of shape (2*rows+1, 2*cols+1) with values 0 (open) and 1 (wall).
    """
    if rng is None:
        rng = np.random.default_rng()
    maze = new_maze(rows, cols)
    maze_state = np.zeros((rows, cols), dtype=bool)
    memory = []

    sr, sc = start_cell
    maze_state[sr, sc] = True
    carve_cell(maze, sr, sc)
    memory.append((sr, sc))

    while memory:
        r, c = memory[-1]
        options = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not maze_state[nr, nc]:
                options.append((nr, nc))
        if not options:
            memory.pop()
            continue
        nr, nc = options[int(rng.integers(len(options)))]
        maze_state[nr, nc] = True
        carve_between(maze, r, c, nr, nc)
        memory.append((nr, nc))

    return maze
