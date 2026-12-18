"""Prim-style maze generation.

Every maze cell is represented by a vector of depth 5:
    [visited, wall_up, wall_down, wall_left, wall_right]
where wall flags are 1 when the wall is closed and 0 when it is opened.
The `memory` list holds frontier walls (cell row, cell column, direction).
A random frontier wall is selected; if the cell beyond it is unvisited,
the wall is opened and the new cell's walls join the frontier. Finally the
wall-status matrix is converted into the standard 0/1 maze format.
"""
from __future__ import annotations

import random
from typing import List, Tuple

import numpy as np

from algorithms.common import Cell, cell_indices

UP, DOWN, LEFT, RIGHT = 0, 1, 2, 3
STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))
OPPOSITE = (DOWN, UP, RIGHT, LEFT)


def generate_maze(shape: Tuple[int, int], start: Cell, rng: random.Random) -> np.ndarray:
    """Generate a connected, acyclic maze with Prim's algorithm.

    Args:
        shape: (rows, cols) of the maze matrix.
        start: starting cell position in matrix coordinates (odd indices).
        rng: random generator used to pick frontier walls.

    Returns:
        uint8 numpy array with values 0 and 1.
    """
    h, w = shape
    row_idx = cell_indices(h)
    col_idx = cell_indices(w)
    rows, cols = len(row_idx), len(col_idx)

    # Cell vector: [visited, wall_up, wall_down, wall_left, wall_right]
    cells = np.zeros((rows, cols, 5), dtype=np.uint8)
    cells[:, :, 1:] = 1

    si = (start[0] - 1) // 2
    sj = (start[1] - 1) // 2
    cells[si, sj, 0] = 1
    memory: List[Tuple[int, int, int]] = []

    def add_frontier(i: int, j: int) -> None:
        for d, (di, dj) in enumerate(STEPS):
            ni, nj = i + di, j + dj
            if 0 <= ni < rows and 0 <= nj < cols and cells[ni, nj, 0] == 0:
                memory.append((i, j, d))

    add_frontier(si, sj)
    while memory:
        k = rng.randrange(len(memory))
        memory[k], memory[-1] = memory[-1], memory[k]
        i, j, d = memory.pop()
        di, dj = STEPS[d]
        ni, nj = i + di, j + dj
        if cells[ni, nj, 0]:
            continue
        cells[i, j, 1 + d] = 0
        cells[ni, nj, 1 + OPPOSITE[d]] = 0
        cells[ni, nj, 0] = 1
        add_frontier(ni, nj)

    # Convert the wall-status matrix into the standard maze format.
    maze = np.ones((h, w), dtype=np.uint8)
    for i in range(rows):
        for j in range(cols):
            r, c = row_idx[i], col_idx[j]
            maze[r, c] = 0
            for d in (DOWN, RIGHT):
                ni, nj = i + STEPS[d][0], j + STEPS[d][1]
                if ni < rows and nj < cols and cells[i, j, 1 + d] == 0:
                    maze[(r + row_idx[ni]) // 2, (c + col_idx[nj]) // 2] = 0
    return maze
