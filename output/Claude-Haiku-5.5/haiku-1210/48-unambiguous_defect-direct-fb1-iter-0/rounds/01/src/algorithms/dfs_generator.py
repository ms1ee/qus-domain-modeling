"""DFS (recursive backtracker) maze generation.

The algorithm carves a perfect maze on a grid of cells. The output matrix has
shape (2*cells_h+1, 2*cells_w+1); cell (i, j) lives at matrix position
(2i+1, 2j+1) and walls/passages sit at the in-between positions.
"""

import random

import numpy as np

from config import NEIGHBOR_OFFSETS, PATH_VALUE, WALL_VALUE


def generate_dfs_maze(cells_h, cells_w, start_cell=(0, 0), rng=None):
    """Generate a maze with iterative depth-first search.

    Args:
        cells_h: number of cell rows (>= 1).
        cells_w: number of cell columns (>= 1).
        start_cell: (row, col) cell index where carving begins.
        rng: optional random.Random instance used to pick neighbours.

    Returns:
        uint8 numpy array of shape (2*cells_h+1, 2*cells_w+1) with 0 = path and 1 = wall.

    Raises:
        ValueError: if the dimensions or start cell are invalid.
    """
    if cells_h < 1 or cells_w < 1:
        raise ValueError("cell grid must have at least one row and one column")
    sr, sc = start_cell
    if not (0 <= sr < cells_h and 0 <= sc < cells_w):
        raise ValueError(f"start cell {start_cell} is outside the cell grid")
    if rng is None:
        rng = random.Random()

    height = 2 * cells_h + 1
    width = 2 * cells_w + 1
    maze_map = np.full((height, width), WALL_VALUE, dtype=np.uint8)   # maze shape
    maze_state = np.zeros((cells_h, cells_w), dtype=np.uint8)          # visit status

    memory = [(sr, sc)]  # DFS stack of visited cells
    maze_state[sr, sc] = 1
    maze_map[2 * sr + 1, 2 * sc + 1] = PATH_VALUE

    while memory:
        r, c = memory[-1]
        unvisited = []
        for dr, dc in NEIGHBOR_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < cells_h and 0 <= nc < cells_w and maze_state[nr, nc] == 0:
                unvisited.append((nr, nc))
        if not unvisited:
            memory.pop()
            continue
        nr, nc = unvisited[rng.randrange(len(unvisited))]
        maze_state[nr, nc] = 1
        # Knock down the wall between (r, c) and (nr, nc).
        maze_map[r + nr + 1, c + nc + 1] = PATH_VALUE
        maze_map[2 * nr + 1, 2 * nc + 1] = PATH_VALUE
        memory.append((nr, nc))

    return maze_map
