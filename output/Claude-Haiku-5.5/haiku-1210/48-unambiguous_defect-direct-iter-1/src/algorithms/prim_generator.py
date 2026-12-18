"""Prim's algorithm maze generation.

A cell information vector of depth 5 is kept for every cell:
    index 0: visited flag
    index 1: north wall status (1 = wall, 0 = open)
    index 2: south wall status
    index 3: west wall status
    index 4: east wall status
The wall status matrix is finally converted into the standard maze format
(0 = path, 1 = wall) with the cell grid on even coordinates.
"""

import time

import numpy as np

from algorithms.common import find_farthest_cell, resolve_generation_start, validate_size

# (row_delta, col_delta, wall_index, opposite_wall_index)
_DIRECTIONS = (
    (-1, 0, 1, 2),
    (1, 0, 2, 1),
    (0, -1, 3, 4),
    (0, 1, 4, 3),
)


def generate_prim(size, start_point=None, seed=None):
    """Generate a perfect maze with Prim's algorithm.

    Args:
        size: maze dimension (the matrix is size x size).
        start_point: [row, col] starting point; None means [0, 0].
        seed: optional random seed for reproducibility.

    Returns:
        dict with maze_matrix (uint8, values 0/1), start_point, end_point,
        generation_time, and memory_peak (maximum frontier size).
    """
    size = validate_size(size)
    start = resolve_generation_start(start_point, size)
    rng = np.random.default_rng(seed)

    began = time.perf_counter()
    cells = (size + 1) // 2
    cell_info = np.ones((cells, cells, 5), dtype=np.uint8)
    cell_info[:, :, 0] = 0

    si, sj = start[0] // 2, start[1] // 2
    cell_info[si, sj, 0] = 1
    memory = [(si, sj, d) for d in range(len(_DIRECTIONS))]  # frontier edges
    memory_peak = len(memory)

    while memory:
        idx = int(rng.integers(len(memory)))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        ci, cj, d = memory.pop()
        dr, dc, wall, opposite = _DIRECTIONS[d]
        ni, nj = ci + dr, cj + dc
        if not (0 <= ni < cells and 0 <= nj < cells):
            continue
        if cell_info[ni, nj, 0]:
            continue
        cell_info[ci, cj, wall] = 0
        cell_info[ni, nj, opposite] = 0
        cell_info[ni, nj, 0] = 1
        for nd in range(len(_DIRECTIONS)):
            memory.append((ni, nj, nd))
        memory_peak = max(memory_peak, len(memory))

    maze = _wall_status_to_maze(cell_info, size, cells)
    elapsed = time.perf_counter() - began
    end = find_farthest_cell(maze == 0, start)
    return {
        "maze_matrix": maze,
        "start_point": [int(start[0]), int(start[1])],
        "end_point": [int(end[0]), int(end[1])],
        "generation_time": float(elapsed),
        "memory_peak": int(memory_peak),
    }


def _wall_status_to_maze(cell_info, size, cells):
    """Convert the cell wall-status vector into a 0/1 maze matrix."""
    maze = np.ones((size, size), dtype=np.uint8)
    for i in range(cells):
        for j in range(cells):
            r, c = 2 * i, 2 * j
            maze[r, c] = 0
            if cell_info[i, j, 4] == 0:
                maze[r, c + 1] = 0
            if cell_info[i, j, 2] == 0:
                maze[r + 1, c] = 0
    return maze
