"""Prim's algorithm based maze generation."""

import numpy as np

from algorithms.common import CELL_OFFSETS, PATH, WALL


def generate_prim_maze(shape, start, rng):
    """Carve a perfect maze with randomized Prim's algorithm.

    The memory list holds the walls on the frontier of the carved region.
    A random frontier wall is picked each step; if the cell behind it is not
    yet visited, the wall and that cell are opened.

    Args:
        shape: (rows, cols) of the maze matrix.
        start: (row, col) cell coordinates; both values must be even.
        rng: numpy random Generator.

    Returns:
        Tuple (maze_map, maze_state): uint8 0/1 maze matrix and visit flags.
    """
    rows, cols = shape
    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)
    memory = []

    def open_cell(r, c):
        maze_map[r, c] = PATH
        maze_state[r, c] = 1
        for dr, dc in CELL_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze_state[nr, nc] == 0:
                memory.append((r + (dr // 2), c + (dc // 2), nr, nc))

    sr, sc = start
    open_cell(sr, sc)
    while memory:
        idx = int(rng.integers(len(memory)))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        wr, wc, nr, nc = memory.pop()
        if maze_state[nr, nc]:
            continue
        maze_map[wr, wc] = PATH
        open_cell(nr, nc)

    return maze_map, maze_state
