"""PRIM maze generation.

Each cell is described by a vector of depth 5:
index 0 = visited flag, index 1 = north wall, 2 = east wall,
3 = south wall, 4 = west wall (1 = wall present, 0 = passage open).
The wall status grid is converted to the standard 0/1 maze matrix at the end.
"""

import random

import numpy as np

from config import PATH_VALUE, WALL_VALUE

VECTOR_DEPTH = 5
FIELD_VISITED = 0
WALL_NORTH = 1
WALL_EAST = 2
WALL_SOUTH = 3
WALL_WEST = 4

_DIRECTIONS = {
    WALL_NORTH: (-1, 0),
    WALL_EAST: (0, 1),
    WALL_SOUTH: (1, 0),
    WALL_WEST: (0, -1),
}
_OPPOSITE = {
    WALL_NORTH: WALL_SOUTH,
    WALL_SOUTH: WALL_NORTH,
    WALL_EAST: WALL_WEST,
    WALL_WEST: WALL_EAST,
}


def generate_prim_maze(cells_h, cells_w, start_cell=(0, 0), rng=None):
    """Generate a maze with randomised Prim's algorithm.

    Args:
        cells_h: number of cell rows (>= 1).
        cells_w: number of cell columns (>= 1).
        start_cell: (row, col) cell index from which growth begins.
        rng: optional random.Random instance.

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

    # Cell vector storage: shape (cells_h, cells_w, 5); all walls initially present.
    info = np.ones((cells_h, cells_w, VECTOR_DEPTH), dtype=np.uint8)
    info[:, :, FIELD_VISITED] = 0
    memory = []  # frontier list of (row, col, direction) candidate edges

    def mark_visited(r, c):
        info[r, c, FIELD_VISITED] = 1
        for d, (dr, dc) in _DIRECTIONS.items():
            nr, nc = r + dr, c + dc
            if 0 <= nr < cells_h and 0 <= nc < cells_w and info[nr, nc, FIELD_VISITED] == 0:
                memory.append((r, c, d))

    mark_visited(sr, sc)
    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        r, c, d = memory.pop()
        dr, dc = _DIRECTIONS[d]
        nr, nc = r + dr, c + dc
        if info[nr, nc, FIELD_VISITED] == 1:
            continue
        # Open the wall between the two cells.
        info[r, c, d] = 0
        info[nr, nc, _OPPOSITE[d]] = 0
        mark_visited(nr, nc)

    return _wall_status_to_maze(info)


def _wall_status_to_maze(info):
    """Convert the per-cell wall vector grid into a standard 0/1 maze matrix."""
    cells_h, cells_w, _ = info.shape
    height = 2 * cells_h + 1
    width = 2 * cells_w + 1
    maze_map = np.full((height, width), WALL_VALUE, dtype=np.uint8)
    for r in range(cells_h):
        for c in range(cells_w):
            maze_map[2 * r + 1, 2 * c + 1] = PATH_VALUE
            if info[r, c, WALL_EAST] == 0:
                maze_map[2 * r + 1, 2 * c + 2] = PATH_VALUE
            if info[r, c, WALL_SOUTH] == 0:
                maze_map[2 * r + 2, 2 * c + 1] = PATH_VALUE
    return maze_map
