"""Prim-style maze generation on a cell lattice.

Each lattice cell is described by a vector of depth 5: a visit flag followed by
the open/closed status of its four walls (up, down, left, right). Walls on the
frontier are recorded in a `memory` list; a random frontier wall is opened
whenever it leads to an unvisited cell. The wall-status matrix is finally
converted into a standard 0/1 maze matrix.
"""

import numpy as np

from algorithms.common import in_bounds
from config import DIRECTIONS, OPPOSITE_DIRECTION, PATH, WALL

VISITED = 0          # index of the visit flag in the cell vector
WALL_SLOT = 1        # wall slot for direction d is WALL_SLOT + d (1 = closed, 0 = open)


def generate_maze(rows, cols, start_point, rng):
    """Generate a maze of shape (rows, cols) grown from start_point.

    Args:
        rows: number of rows.
        cols: number of columns.
        start_point: validated [row, column] start coordinates.
        rng: random.Random instance used for frontier selection.

    Returns:
        numpy.ndarray of dtype int32 with values 0 (path) and 1 (wall).
    """
    sr, sc = start_point
    cells = np.zeros((rows, cols, 5), dtype=np.uint8)
    cells[:, :, WALL_SLOT:] = 1  # every wall starts closed

    cells[sr, sc, VISITED] = 1
    memory = []  # frontier walls as (row, col, direction)
    _push_frontier(memory, sr, sc, rows, cols)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        r, c, d = memory.pop()
        dr, dc = DIRECTIONS[d]
        nr, nc = r + 2 * dr, c + 2 * dc
        if not in_bounds(nr, nc, rows, cols) or cells[nr, nc, VISITED]:
            continue
        cells[r, c, WALL_SLOT + d] = 0
        cells[nr, nc, WALL_SLOT + OPPOSITE_DIRECTION[d]] = 0
        cells[nr, nc, VISITED] = 1
        _push_frontier(memory, nr, nc, rows, cols)

    return _wall_matrix_to_maze(cells, rows, cols)


def _push_frontier(memory, row, col, rows, cols):
    """Record every in-bounds wall of the cell at (row, col) on the memory list."""
    for d, (dr, dc) in enumerate(DIRECTIONS):
        if in_bounds(row + 2 * dr, col + 2 * dc, rows, cols):
            memory.append((row, col, d))


def _wall_matrix_to_maze(cells, rows, cols):
    """Convert the cell/wall status matrix into a standard int32 maze matrix."""
    maze = np.ones((rows, cols), dtype=np.int32)
    for r in range(rows):
        for c in range(cols):
            if not cells[r, c, VISITED]:
                continue
            maze[r, c] = PATH
            for d, (dr, dc) in enumerate(DIRECTIONS):
                if cells[r, c, WALL_SLOT + d] == 0:
                    maze[r + dr, c + dc] = PATH
    return maze
