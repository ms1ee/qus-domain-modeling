"""PRIM maze generation.

Each cell carries a 5-element vector: [visited, wall_N, wall_S, wall_W, wall_E].
A `memory` list holds the frontier edges (cell, direction). A random frontier
edge is selected at every step; if it leads to an unvisited cell the wall is
removed and the new cell's frontier edges are added. The wall status matrix is
finally converted to the standard 0/1 maze format.
"""
from __future__ import annotations

import random
from typing import Any, Dict, Optional, Tuple

import numpy as np

from config import PATH, WALL
from utils.grid import padded_shape

# (d_row, d_col, wall index of this direction, wall index of opposite direction)
PRIM_DIRECTIONS = (
    (-1, 0, 1, 2),  # North: own N wall, neighbour's S wall
    (1, 0, 2, 1),   # South
    (0, -1, 3, 4),  # West
    (0, 1, 4, 3),   # East
)
VISITED = 0


def generate_prim_maze(
    rows: int,
    cols: int,
    start_cell: Tuple[int, int],
    rng: Optional[random.Random] = None,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Generate an odd-sized maze internally using PRIM's algorithm.

    Args:
        rows: requested number of rows.
        cols: requested number of columns.
        start_cell: (cell_row, cell_col) where the spanning tree grows from.
        rng: random generator instance.

    Returns:
        (maze uint8 array of shape padded_shape(rows, cols), statistics dict)
    """
    if rng is None:
        rng = random.Random()
    mr, mc = padded_shape(rows, cols)
    cell_rows = (mr - 1) // 2
    cell_cols = (mc - 1) // 2
    s_row, s_col = int(start_cell[0]), int(start_cell[1])
    if not (0 <= s_row < cell_rows and 0 <= s_col < cell_cols):
        raise ValueError(f"start cell {(s_row, s_col)} is outside the cell grid")

    # Vector of depth 5 per cell: visited flag and four wall statuses.
    cell_state = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
    cell_state[:, :, 1:] = 1  # every wall starts present

    memory: list = []  # frontier edges: (row, col, d_row, d_col)

    def add_frontier(row: int, col: int) -> None:
        for d_row, d_col, _, _ in PRIM_DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols:
                memory.append((row, col, d_row, d_col))

    cell_state[s_row, s_col, VISITED] = 1
    add_frontier(s_row, s_col)
    memory_peak = len(memory)
    edges_carved = 0

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        row, col, d_row, d_col = memory.pop()
        n_row, n_col = row + d_row, col + d_col
        if cell_state[n_row, n_col, VISITED]:
            continue
        wall_here, wall_there = _wall_indices(d_row, d_col)
        cell_state[row, col, wall_here] = 0
        cell_state[n_row, n_col, wall_there] = 0
        cell_state[n_row, n_col, VISITED] = 1
        edges_carved += 1
        add_frontier(n_row, n_col)
        memory_peak = max(memory_peak, len(memory))

    # Convert the wall status matrix into the standard maze format.
    maze = np.full((mr, mc), WALL, dtype=np.uint8)
    for row in range(cell_rows):
        for col in range(cell_cols):
            maze[2 * row + 1, 2 * col + 1] = PATH
            if cell_state[row, col, 4] == 0:  # east wall removed
                maze[2 * row + 1, 2 * col + 2] = PATH
            if cell_state[row, col, 2] == 0:  # south wall removed
                maze[2 * row + 2, 2 * col + 1] = PATH

    stats = {
        "cells": int(cell_rows * cell_cols),
        "visited_cells": int(cell_state[:, :, VISITED].sum()),
        "edges_carved": edges_carved,
        "memory_peak": memory_peak,
    }
    return maze, stats


def _wall_indices(d_row: int, d_col: int) -> Tuple[int, int]:
    """Return the wall indices (own side, neighbour side) for a direction."""
    for dr, dc, own, opposite in PRIM_DIRECTIONS:
        if dr == d_row and dc == d_col:
            return own, opposite
    raise ValueError(f"invalid direction {(d_row, d_col)}")
