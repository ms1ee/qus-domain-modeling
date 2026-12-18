"""Randomised Prim maze generation driven by a wall-state representation."""

import numpy as np

from algorithms.dfs_generator import snap_to_node
from config import DIRECTIONS, PATH_VALUE, PRIM_DTYPE, WALL_VALUE

# Opposite wall index for each direction index (up<->down, left<->right)
OPPOSITE = {0: 1, 1: 0, 2: 3, 3: 2}


def generate_prim_maze(rows, cols, start_point, rng):
    """Generate a perfect maze with Prim's algorithm.

    Each node keeps a visit flag and the status of its four walls. Opened walls
    are recorded in a memory list; the frontier of candidate walls is sampled
    randomly so the resulting maze is connected and acyclic.

    Args:
        rows: number of matrix rows.
        cols: number of matrix columns.
        start_point: [row, col] of the seed node (snapped to the node grid).
        rng: numpy random Generator.

    Returns:
        numpy.ndarray of dtype int32 with 0 = path and 1 = wall.
    """
    maze_map = np.full((rows, cols), WALL_VALUE, dtype=PRIM_DTYPE)
    visited = np.zeros((rows, cols), dtype=bool)
    walls = np.ones((rows, cols, 4), dtype=bool)  # True = wall closed
    memory = []  # opened walls: (row, col, direction)
    frontier = []  # candidate walls: (row, col, direction)

    root = snap_to_node(start_point)
    visited[root] = True
    maze_map[root] = PATH_VALUE

    def add_frontier(r, c):
        for d, (dr, dc) in enumerate(DIRECTIONS):
            nr, nc = r + 2 * dr, c + 2 * dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[nr, nc]:
                frontier.append((r, c, d))

    add_frontier(root[0], root[1])

    while frontier:
        idx = int(rng.integers(len(frontier)))
        frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
        r, c, d = frontier.pop()
        dr, dc = DIRECTIONS[d]
        nr, nc = r + 2 * dr, c + 2 * dc
        if visited[nr, nc]:
            continue
        walls[r, c, d] = False
        walls[nr, nc, OPPOSITE[d]] = False
        memory.append((r, c, d))
        visited[nr, nc] = True
        maze_map[nr, nc] = PATH_VALUE
        maze_map[r + dr, c + dc] = PATH_VALUE
        add_frontier(nr, nc)

    return maze_map
