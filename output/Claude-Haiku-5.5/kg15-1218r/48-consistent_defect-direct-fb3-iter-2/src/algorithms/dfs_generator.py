"""Depth-first-search (recursive backtracker) maze generation.

The maze matrix is built on a cell lattice whose cells sit at even indices.
Walls occupy the odd positions between cells and the pillars at odd/odd
positions. A DFS from the start cell carves a spanning tree, so the result is
acyclic and connected.
"""

import random

import numpy as np

from config import PATH, WALL
from utils.grid_utils import DIRECTIONS, cell_count, farthest_cell, snap_to_cell

OFFSET = 0


def generate_dfs_maze(rows, cols, start_point=(0, 0), rng=None):
    """Generate a maze with DFS.

    Args:
        rows: Matrix row count.
        cols: Matrix column count.
        start_point: Requested [row, col] start; snapped to the cell lattice.
        rng: Optional random.Random instance.

    Returns:
        (maze_matrix uint8, start tuple, end tuple)
    """
    rng = rng if rng is not None else random.Random()
    cell_rows = cell_count(rows, OFFSET)
    cell_cols = cell_count(cols, OFFSET)
    if cell_rows < 1 or cell_cols < 1:
        raise ValueError(f"maze size {rows}x{cols} is too small for DFS generation")

    start = snap_to_cell(start_point, OFFSET, cell_rows, cell_cols)
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

    start_cell = ((start[0] - OFFSET) // 2, (start[1] - OFFSET) // 2)
    maze_state[start_cell] = 1
    maze_map[start] = PATH
    memory = [start_cell]

    while memory:
        cr, cc = memory[-1]
        options = []
        for dr, dc in DIRECTIONS:
            nr, nc = cr + dr, cc + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and maze_state[nr, nc] == 0:
                options.append((nr, nc))
        if not options:
            memory.pop()
            continue

        nr, nc = rng.choice(options)
        maze_state[nr, nc] = 1
        p1 = (OFFSET + 2 * cr, OFFSET + 2 * cc)
        p2 = (OFFSET + 2 * nr, OFFSET + 2 * nc)
        maze_map[p1] = PATH
        maze_map[p2] = PATH
        maze_map[(p1[0] + p2[0]) // 2, (p1[1] + p2[1]) // 2] = PATH
        memory.append((nr, nc))

    end, _ = farthest_cell(maze_map, start)
    return maze_map, start, end
