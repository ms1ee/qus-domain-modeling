"""Prim's algorithm maze generation."""

import random
from typing import Optional, Tuple

import numpy as np

from algorithms.common import DIRECTIONS, PATH_VALUE, WALL_VALUE, cell_positions

Coord = Tuple[int, int]


def generate_prim_maze(
    rows: int,
    cols: int,
    start_point: Coord = (1, 1),
    rng: Optional[random.Random] = None,
) -> Tuple[np.ndarray, Coord, Coord]:
    """Generate a perfect maze with randomised Prim's algorithm.

    Each lattice cell keeps a state vector of depth 5:
    [visited flag, up wall open, down wall open, left wall open, right wall open].

    Returns:
        (maze_matrix int32 with 0 = path and 1 = wall, start, end)
    """
    rng = rng or random.Random()
    sr, sc = int(start_point[0]), int(start_point[1])
    if not (0 <= sr < rows and 0 <= sc < cols):
        raise ValueError(f"start_point {[sr, sc]} is out of bounds for ({rows}, {cols})")

    row_cells = cell_positions(rows, sr % 2)
    col_cells = cell_positions(cols, sc % 2)
    ch, cw = len(row_cells), len(col_cells)

    state = np.zeros((ch, cw, 5), dtype=np.uint8)
    si, sj = sr // 2, sc // 2
    state[si, sj, 0] = 1

    memory = []  # opened-wall candidates: (cell_i, cell_j, direction index)

    def add_frontier(i: int, j: int) -> None:
        for k, (dr, dc) in enumerate(DIRECTIONS):
            ti, tj = i + dr, j + dc
            if 0 <= ti < ch and 0 <= tj < cw and not state[ti, tj, 0]:
                memory.append((i, j, k))

    add_frontier(si, sj)
    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        ci, cj, k = memory.pop()
        dr, dc = DIRECTIONS[k]
        ni, nj = ci + dr, cj + dc
        if state[ni, nj, 0]:
            continue
        state[ci, cj, 1 + k] = 1
        state[ni, nj, 1 + (k ^ 1)] = 1  # opposite direction index
        state[ni, nj, 0] = 1
        add_frontier(ni, nj)

    maze = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
    for i in range(ch):
        for j in range(cw):
            if state[i, j, 0]:
                maze[row_cells[i], col_cells[j]] = PATH_VALUE
            for k, (dr, dc) in enumerate(DIRECTIONS):
                if state[i, j, 1 + k]:
                    ni, nj = i + dr, j + dc
                    maze[
                        (row_cells[i] + row_cells[ni]) // 2,
                        (col_cells[j] + col_cells[nj]) // 2,
                    ] = PATH_VALUE

    end = (row_cells[-1], col_cells[-1])
    return maze, (sr, sc), end
