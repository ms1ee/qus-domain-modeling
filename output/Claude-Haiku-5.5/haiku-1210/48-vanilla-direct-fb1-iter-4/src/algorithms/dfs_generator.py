"""Depth-first (recursive backtracker) maze generation.

Two matrices are maintained: maze_map (the maze shape, uint8) and maze_state
(bool cell visit status). A memory stack records the DFS states; from the
current cell a random unvisited neighbour is chosen and carved, otherwise the
search backtracks. The result is a perfect maze: acyclic and fully connected.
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


def generate(size, start_point=(0, 0), seed=None):
    """Generate a maze with DFS.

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

    maze_map = new_wall_matrix(height, width)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)
    memory = [start_cell]
    maze_state[start_cell] = True
    carve_cell(maze_map, start_cell)

    while memory:
        r, c = memory[-1]
        options = []
        for dr, dc in CELL_DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and not maze_state[nr, nc]:
                options.append((nr, nc))
        if not options:
            memory.pop()
            continue
        nxt = rng.choice(options)
        maze_state[nxt] = True
        carve_passage(maze_map, (r, c), nxt)
        carve_cell(maze_map, nxt)
        memory.append(nxt)

    elapsed = time.perf_counter() - began
    return {
        "maze_matrix": maze_map,
        "start_point": list(start_matrix),
        "end_point": matrix_end_point(cell_rows, cell_cols),
        "generation_time": elapsed,
        "algorithm": "dfs",
    }
