"""Randomized Prim maze generation.

Cells live at odd matrix coordinates (1, 3, 5, ...). Each cell keeps a
depth-3 state vector: [visited flag, wall-to-right opened, wall-below opened].
Opened walls are recorded in a ``memory`` list of candidate frontier edges.
"""

import numpy as np

from config import DIRECTIONS, PATH_VALUE, WALL_VALUE

VISITED = 0
OPEN_RIGHT = 1
OPEN_DOWN = 2


def generate_prim_maze(rows, cols, start, rng):
    """Generate a perfect maze with randomized Prim's algorithm.

    Args:
        rows: number of matrix rows (>= 3).
        cols: number of matrix columns (>= 3).
        start: (row, col) cell start with both coordinates odd.
        rng: random.Random-like object providing ``randrange``.

    Returns:
        numpy.ndarray of dtype int32 with 0 = path and 1 = wall.
    """
    cell_rows = (rows - 1) // 2
    cell_cols = (cols - 1) // 2
    if cell_rows < 1 or cell_cols < 1:
        raise ValueError("maze size is too small for PRIM generation (need at least 3x3)")

    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
    cell_state = np.zeros((cell_rows, cell_cols, 3), dtype=np.uint8)
    memory = []

    def carve_cell(ci, cj):
        cell_state[ci, cj, VISITED] = 1
        maze_map[2 * ci + 1, 2 * cj + 1] = PATH_VALUE
        for dr, dc in DIRECTIONS:
            ni, nj = ci + dr, cj + dc
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not cell_state[ni, nj, VISITED]:
                memory.append((ci, cj, ni, nj))

    def open_wall(ci, cj, ni, nj):
        if ni == ci:  # horizontal neighbours
            lo_j = min(cj, nj)
            cell_state[ci, lo_j, OPEN_RIGHT] = 1
            maze_map[2 * ci + 1, 2 * lo_j + 2] = PATH_VALUE
        else:         # vertical neighbours
            lo_i = min(ci, ni)
            cell_state[lo_i, cj, OPEN_DOWN] = 1
            maze_map[2 * lo_i + 2, 2 * cj + 1] = PATH_VALUE

    start_ci = (start[0] - 1) // 2
    start_cj = (start[1] - 1) // 2
    carve_cell(start_ci, start_cj)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        ci, cj, ni, nj = memory.pop()
        if cell_state[ni, nj, VISITED]:
            continue
        open_wall(ci, cj, ni, nj)
        carve_cell(ni, nj)

    return maze_map
