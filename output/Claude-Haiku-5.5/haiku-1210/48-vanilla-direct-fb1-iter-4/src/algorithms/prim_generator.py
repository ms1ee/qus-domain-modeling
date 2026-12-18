"""Prim-style maze generation.

A state vector of depth 5 is kept for every cell: channel 0 is the visit flag
and channels 1-4 are the wall statuses (up, down, left, right; True = wall
still closed). Walls on the frontier are kept in a memory list; a random wall is
picked and opened when it leads to an unvisited cell. The wall status matrix is
then converted into the standard 0/1 maze format.
"""

import random
import time

import numpy as np

from algorithms._common import (
    CELL_DIRECTIONS,
    carve_cell,
    carve_passage,
    grid_dimensions,
    matrix_end_point,
    new_wall_matrix,
    normalize_size,
    resolve_start_cell,
)

VISIT_CHANNEL = 0
WALL_CHANNEL_OFFSET = 1  # wall channel for direction d is 1 + d


def _push_frontier_walls(frontier, cell, state, cell_rows, cell_cols):
    """Record walls of a cell that lead to in-bounds, unvisited cells."""
    r, c = cell
    for d, (dr, dc) in enumerate(CELL_DIRECTIONS):
        nr, nc = r + dr, c + dc
        if 0 <= nr < cell_rows and 0 <= nc < cell_cols and not state[nr, nc, VISIT_CHANNEL]:
            frontier.append((r, c, d))


def _to_standard_matrix(state, height, width):
    """Convert the cell wall-status vector into the uint8 maze matrix."""
    cell_rows, cell_cols = state.shape[0], state.shape[1]
    maze = new_wall_matrix(height, width)
    for r in range(cell_rows):
        for c in range(cell_cols):
            if state[r, c, VISIT_CHANNEL]:
                carve_cell(maze, (r, c))
            # Down and right walls are the only ones needed; up/left mirror them.
            if r + 1 < cell_rows and not state[r, c, WALL_CHANNEL_OFFSET + 1]:
                carve_passage(maze, (r, c), (r + 1, c))
            if c + 1 < cell_cols and not state[r, c, WALL_CHANNEL_OFFSET + 3]:
                carve_passage(maze, (r, c), (r, c + 1))
    return maze


def generate(size, start_point=(0, 0), seed=None):
    """Generate a maze with the Prim algorithm.

    Args:
        size: int or (rows, cols) matrix dimensions of the maze.
        start_point: [row, col] starting point in the maze matrix (default [0, 0]).
        seed: optional random seed for reproducibility.

    Returns:
        dict with keys maze_matrix (uint8 ndarray of 0/1), start_point,
        end_point (both [row, col]), generation_time (seconds) and algorithm.

    Raises:
        ValueError for invalid size or start point.
    """
    height, width = normalize_size(size)
    cell_rows, cell_cols = grid_dimensions(height, width)
    start_cell, start_matrix = resolve_start_cell(start_point, height, width)

    rng = random.Random(seed)
    began = time.perf_counter()

    state = np.zeros((cell_rows, cell_cols, 5), dtype=bool)
    state[:, :, WALL_CHANNEL_OFFSET:] = True  # all walls closed initially
    state[start_cell[0], start_cell[1], VISIT_CHANNEL] = True

    frontier = []
    _push_frontier_walls(frontier, start_cell, state, cell_rows, cell_cols)

    while frontier:
        idx = rng.randrange(len(frontier))
        frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
        r, c, d = frontier.pop()
        dr, dc = CELL_DIRECTIONS[d]
        nr, nc = r + dr, c + dc
        if not (0 <= nr < cell_rows and 0 <= nc < cell_cols):
            continue
        if state[nr, nc, VISIT_CHANNEL]:
            continue
        state[r, c, WALL_CHANNEL_OFFSET + d] = False
        state[nr, nc, WALL_CHANNEL_OFFSET + (d ^ 1)] = False
        state[nr, nc, VISIT_CHANNEL] = True
        _push_frontier_walls(frontier, (nr, nc), state, cell_rows, cell_cols)

    maze_map = _to_standard_matrix(state, height, width)
    elapsed = time.perf_counter() - began
    return {
        "maze_matrix": maze_map,
        "start_point": list(start_matrix),
        "end_point": matrix_end_point(cell_rows, cell_cols),
        "generation_time": elapsed,
        "algorithm": "prim",
    }
