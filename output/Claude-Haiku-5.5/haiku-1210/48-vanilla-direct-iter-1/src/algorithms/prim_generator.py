"""Prim-based randomized maze generation.

Each cell is represented by a vector of depth 5:
    [visited, up_wall, down_wall, left_wall, right_wall]
Walls are opened from a randomly chosen candidate wall in ``memory``, which
keeps the resulting maze connected and acyclic.
"""

import numpy as np

from config import DIRECTIONS
from utils.grid import normalize_size, validate_start_in_size

CELL_DEPTH = 5


def _push_walls(memory, ci, cj, cell_rows, cell_cols):
    """Record every candidate wall of cell (ci, cj) that leads inside the grid."""
    for d, (dr, dc) in enumerate(DIRECTIONS):
        ni, nj = ci + dr, cj + dc
        if 0 <= ni < cell_rows and 0 <= nj < cell_cols:
            memory.append((ci, cj, d))


def _cells_to_maze(cells, rows, cols):
    """Convert the cell wall-status vectors into a 0/1 maze matrix."""
    maze = np.ones((rows, cols), dtype=np.uint8)
    cell_rows, cell_cols = cells.shape[:2]
    for ci in range(cell_rows):
        for cj in range(cell_cols):
            r, c = 2 * ci, 2 * cj
            maze[r, c] = 0
            if not cells[ci, cj, 1]:
                maze[r - 1, c] = 0
            if not cells[ci, cj, 2]:
                maze[r + 1, c] = 0
            if not cells[ci, cj, 3]:
                maze[r, c - 1] = 0
            if not cells[ci, cj, 4]:
                maze[r, c + 1] = 0
    return maze


def generate_prim_maze(size, start_point=(0, 0), rng=None):
    """Generate a perfect maze using randomized Prim's algorithm.

    Args:
        size: (rows, cols) of the output matrix, or a single int for a square.
        start_point: [row, col] starting cell; snapped to a cell coordinate.
        rng: Optional numpy random Generator.

    Returns:
        numpy.ndarray of dtype uint8 with values 0 (path) and 1 (wall).

    Raises:
        ValueError: On invalid size or out-of-bounds start.
    """
    rows, cols = normalize_size(size)
    start = validate_start_in_size(start_point, rows, cols)
    if rng is None:
        rng = np.random.default_rng()

    cell_rows, cell_cols = (rows + 1) // 2, (cols + 1) // 2
    cells = np.zeros((cell_rows, cell_cols, CELL_DEPTH), dtype=bool)
    cells[:, :, 1:] = True  # all walls closed initially

    sr, sc = start[0] // 2, start[1] // 2
    cells[sr, sc, 0] = True
    memory = []
    _push_walls(memory, sr, sc, cell_rows, cell_cols)

    while memory:
        idx = int(rng.integers(len(memory)))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        ci, cj, d = memory.pop()
        dr, dc = DIRECTIONS[d]
        ni, nj = ci + dr, cj + dc
        if cells[ni, nj, 0]:
            continue  # neighbour already in the maze; wall would create a cycle
        cells[ci, cj, 1 + d] = False
        cells[ni, nj, 1 + (d ^ 1)] = False
        cells[ni, nj, 0] = True
        _push_walls(memory, ni, nj, cell_rows, cell_cols)

    return _cells_to_maze(cells, rows, cols)
