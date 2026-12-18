"""Prim's algorithm maze generation."""

import random

import numpy as np

from config import DIRECTIONS, PATH, WALL


def generate_prim(rows, cols, start_cell=(0, 0), rng=None):
    """Generate a perfect maze with randomized Prim's algorithm.

    Each cell has a depth-5 vector: index 0 is the visited flag and indices
    1-4 are wall flags for north, south, west and east (1 = wall present).

    Args:
        rows: number of cell rows.
        cols: number of cell columns.
        start_cell: (row, col) cell index where growth begins.
        rng: optional random.Random instance.

    Returns:
        (maze_map, stats) where maze_map is a (2*rows+1, 2*cols+1) uint8 matrix
        with values 0 (path) and 1 (wall).
    """
    rng = rng if rng is not None else random.Random()
    cell_info = np.zeros((rows, cols, 5), dtype=np.uint8)
    cell_info[:, :, 1:] = 1  # all walls present initially

    memory = []  # frontier edges: (row, col, direction index)
    memory_peak = 0

    def add_edges(row, col):
        for idx, (d_row, d_col) in enumerate(DIRECTIONS):
            n_row = row + d_row
            n_col = col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and cell_info[n_row, n_col, 0] == 0:
                memory.append((row, col, idx))

    s_row, s_col = start_cell
    cell_info[s_row, s_col, 0] = 1
    add_edges(s_row, s_col)
    memory_peak = len(memory)

    while memory:
        pick = rng.randrange(len(memory))
        memory[pick], memory[-1] = memory[-1], memory[pick]
        row, col, idx = memory.pop()
        d_row, d_col = DIRECTIONS[idx]
        n_row = row + d_row
        n_col = col + d_col
        if cell_info[n_row, n_col, 0]:
            continue  # neighbour already visited; edge is stale
        cell_info[row, col, 1 + idx] = 0
        cell_info[n_row, n_col, 1 + (idx ^ 1)] = 0  # opposite direction index
        cell_info[n_row, n_col, 0] = 1
        add_edges(n_row, n_col)
        memory_peak = max(memory_peak, len(memory))

    # Convert the wall-status structure into the standard maze matrix
    maze_map = np.full((2 * rows + 1, 2 * cols + 1), WALL, dtype=np.uint8)
    maze_map[1::2, 1::2] = PATH
    for idx, (d_row, d_col) in enumerate(DIRECTIONS):
        open_rows, open_cols = np.nonzero(cell_info[:, :, 1 + idx] == 0)
        maze_map[2 * open_rows + 1 + d_row, 2 * open_cols + 1 + d_col] = PATH

    stats = {
        "cells": rows * cols,
        "memory_peak": memory_peak,
        "visited_cells": int(np.sum(cell_info[:, :, 0])),
    }
    return maze_map, stats
