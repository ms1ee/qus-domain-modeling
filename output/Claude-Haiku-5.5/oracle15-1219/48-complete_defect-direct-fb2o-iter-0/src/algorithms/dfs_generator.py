"""Depth-first (recursive backtracker) maze generation.

The generator works on a cell grid whose cells sit on even indices. Each
carved step opens the wall between the current cell and a random unvisited
neighbour, keeping every cell reachable from the starting cell.
"""

import numpy as np

from config import PASSABLE, WALL

from .common import iter_cell_neighbors


def generate_dfs_maze(rows, cols, start_cell, rng):
    """Generate a maze with iterative DFS.

    Args:
        rows: Number of matrix rows.
        cols: Number of matrix columns.
        start_cell: ``(row, col)`` even-indexed cell where carving begins.
        rng: A ``random.Random`` instance used for random choices.

    Returns:
        numpy.ndarray: uint8 matrix with values 0 (path) and 1 (wall).
    """
    shape = (rows, cols)
    maze = np.full(shape, WALL, dtype=np.uint8)
    maze_state = np.zeros(shape, dtype=bool)  # visit status matrix
    memory = [start_cell]  # DFS state stack
    maze_state[start_cell] = True
    maze[start_cell] = PASSABLE

    while memory:
        current = memory[-1]
        candidates = [
            (wall, nxt)
            for wall, nxt in iter_cell_neighbors(current, shape)
            if not maze_state[nxt]
        ]
        if not candidates:
            memory.pop()  # backtrack
            continue
        wall, nxt = rng.choice(candidates)
        maze[wall] = PASSABLE
        maze[nxt] = PASSABLE
        maze_state[nxt] = True
        memory.append(nxt)
    return maze
