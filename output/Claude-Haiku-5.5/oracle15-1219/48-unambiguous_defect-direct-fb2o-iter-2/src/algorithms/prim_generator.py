"""Prim's algorithm maze generation."""

import numpy as np

from config import PATH, WALL

# Cell vector layout (depth 5):
#   index 0: visited flag
#   index 1: wall to the up neighbour
#   index 2: wall to the down neighbour
#   index 3: wall to the left neighbour
#   index 4: wall to the right neighbour
_VISITED = 0
_UP, _DOWN, _LEFT, _RIGHT = 1, 2, 3, 4

# (row delta, col delta, wall index on current cell, wall index on neighbour)
_CELL_MOVES = (
    (-1, 0, _UP, _DOWN),
    (1, 0, _DOWN, _UP),
    (0, -1, _LEFT, _RIGHT),
    (0, 1, _RIGHT, _LEFT),
)


def prim_generate(rows, cols, start, rng):
    """Generate a perfect maze with randomized Prim's algorithm.

    Args:
        rows: odd number of matrix rows.
        cols: odd number of matrix columns.
        start: (row, col) passage cell with odd coordinates.
        rng: numpy random Generator.

    Returns:
        (maze_map, maze_state): maze_map is uint8 with 0 path / 1 wall;
        maze_state is uint8 with 1 for visited cells (cell-level).
    """
    n_r = (rows - 1) // 2
    n_c = (cols - 1) // 2

    cells = np.zeros((n_r, n_c, 5), dtype=np.uint8)
    cells[:, :, _UP:] = 1  # all walls present initially

    si = (start[0] - 1) // 2
    sj = (start[1] - 1) // 2
    cells[si, sj, _VISITED] = 1

    frontier = []
    memory = [(si, sj)]

    def add_frontier(i, j):
        for di, dj, wall_here, wall_there in _CELL_MOVES:
            ni, nj = i + di, j + dj
            if 0 <= ni < n_r and 0 <= nj < n_c and not cells[ni, nj, _VISITED]:
                frontier.append((i, j, ni, nj, wall_here, wall_there))

    add_frontier(si, sj)
    while frontier:
        k = int(rng.integers(len(frontier)))
        frontier[k], frontier[-1] = frontier[-1], frontier[k]
        i, j, ni, nj, wall_here, wall_there = frontier.pop()
        if cells[ni, nj, _VISITED]:
            continue
        cells[i, j, wall_here] = 0
        cells[ni, nj, wall_there] = 0
        cells[ni, nj, _VISITED] = 1
        memory.append((ni, nj))
        add_frontier(ni, nj)

    # Convert the cell wall vector into the standard maze matrix.
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)
    for i in range(n_r):
        for j in range(n_c):
            r, c = 2 * i + 1, 2 * j + 1
            maze_map[r, c] = PATH
            maze_state[r, c] = cells[i, j, _VISITED]
            if cells[i, j, _RIGHT] == 0:
                maze_map[r, c + 1] = PATH
            if cells[i, j, _DOWN] == 0:
                maze_map[r + 1, c] = PATH
    return maze_map, maze_state
