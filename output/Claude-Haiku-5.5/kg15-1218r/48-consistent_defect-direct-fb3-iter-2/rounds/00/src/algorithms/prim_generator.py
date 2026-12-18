"""Prim-style maze generation.

Each lattice cell keeps a status vector [visited, up, down, left, right]
where wall flags are 1 when closed and 0 when opened. Frontier walls are kept
in a `memory` list; a random frontier wall is chosen each step, and its far
cell is connected when unvisited, producing a spanning tree. The status grid
is then converted into a standard 0/1 maze matrix.

Cells sit at odd indices, so the default start [1, 1] is a cell.
"""

import random

import numpy as np

from config import PATH
from utils.grid_utils import cell_count, farthest_cell, snap_to_cell

OFFSET = 1
UP, DOWN, LEFT, RIGHT = 1, 2, 3, 4
_STEP = {UP: (-1, 0), DOWN: (1, 0), LEFT: (0, -1), RIGHT: (0, 1)}
_OPPOSITE = {UP: DOWN, DOWN: UP, LEFT: RIGHT, RIGHT: LEFT}


def generate_prim_maze(rows, cols, start_point=(1, 1), rng=None):
    """Generate a maze with Prim's algorithm.

    Returns:
        (maze_matrix int32, start tuple, end tuple)
    """
    rng = rng if rng is not None else random.Random()
    cell_rows = cell_count(rows, OFFSET)
    cell_cols = cell_count(cols, OFFSET)
    if cell_rows < 1 or cell_cols < 1:
        raise ValueError(f"maze size {rows}x{cols} is too small for PRIM generation")

    start = snap_to_cell(start_point, OFFSET, cell_rows, cell_cols)
    start_cell = ((start[0] - OFFSET) // 2, (start[1] - OFFSET) // 2)

    # Status vector per cell: [visited, up, down, left, right]; 1 = closed/visited.
    cell_grid = np.ones((cell_rows, cell_cols, 5), dtype=np.uint8)
    cell_grid[:, :, 0] = 0
    memory = []

    def visit(cr, cc):
        cell_grid[cr, cc, 0] = 1
        for direction, (dr, dc) in _STEP.items():
            nr, nc = cr + dr, cc + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and cell_grid[nr, nc, 0] == 0:
                memory.append((cr, cc, direction))

    visit(start_cell[0], start_cell[1])
    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        cr, cc, direction = memory.pop()
        dr, dc = _STEP[direction]
        nr, nc = cr + dr, cc + dc
        if cell_grid[nr, nc, 0]:
            continue
        cell_grid[cr, cc, direction] = 0
        cell_grid[nr, nc, _OPPOSITE[direction]] = 0
        visit(nr, nc)

    maze = np.ones((rows, cols), dtype=np.int32)
    for r in range(cell_rows):
        for c in range(cell_cols):
            maze[OFFSET + 2 * r, OFFSET + 2 * c] = PATH
            if cell_grid[r, c, RIGHT] == 0:
                maze[OFFSET + 2 * r, OFFSET + 2 * c + 1] = PATH
            if cell_grid[r, c, DOWN] == 0:
                maze[OFFSET + 2 * r + 1, OFFSET + 2 * c] = PATH

    end, _ = farthest_cell(maze, start)
    return maze, start, end
