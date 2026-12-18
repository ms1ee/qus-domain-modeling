"""Prim (randomised frontier) maze generation.

The maze is built on a cell grid whose cells sit at odd coordinates. Each cell
carries a state vector of depth 5:
    [visited, wall_up, wall_down, wall_left, wall_right]
Opened walls are recorded in a ``memory`` list of frontier edges. A random
frontier edge is taken each step; if its target cell is unvisited the wall is
opened and the target is visited. The wall-status grid is then converted into
a standard 0/1 maze matrix (int32).
"""

import time

import numpy as np

from config import DEFAULT_PRIM_START, PATH, WALL
from utils.grid_utils import check_in_bounds, parse_point, parse_size

# Directions: up, down, left, right (row offset, column offset).
STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))
OPPOSITE = (1, 0, 3, 2)

VISITED = 0
WALL_UP = 1
WALL_DOWN = 2
WALL_LEFT = 3
WALL_RIGHT = 4


def generate_prim_maze(size, start_point=DEFAULT_PRIM_START, seed=None):
    """Generate a maze with Prim's algorithm.

    Args:
        size: int or (rows, columns) maze dimensions (must be positive).
        start_point: [row, column] starting position; snapped to the enclosing
            cell when it is not a cell position.
        seed: optional random seed for reproducibility.

    Returns:
        dict with keys maze_matrix (int32, values 0/1), start_point,
        end_point and generation_time.

    Raises:
        ValueError: on invalid size, too small size or out-of-bounds start.
    """
    rows, cols = parse_size(size)
    start = parse_point(start_point, "start_point")
    check_in_bounds(start, (rows, cols), "start_point")

    cell_rows, cell_cols = rows // 2, cols // 2
    if cell_rows < 1 or cell_cols < 1:
        raise ValueError("maze size too small for PRIM generation; need at least 2x2")

    rng = np.random.default_rng(seed)
    began = time.perf_counter()

    state = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
    state[:, :, WALL_UP:] = 1  # every wall starts standing

    si = min(max((start[0] - 1) // 2, 0), cell_rows - 1)
    sj = min(max((start[1] - 1) // 2, 0), cell_cols - 1)

    memory = []  # frontier edges: (cell_row, cell_col, direction)

    def visit(ci, cj):
        state[ci, cj, VISITED] = 1
        for d, (dr, dc) in enumerate(STEPS):
            ni, nj = ci + dr, cj + dc
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not state[ni, nj, VISITED]:
                memory.append((ci, cj, d))

    visit(si, sj)
    while memory:
        idx = int(rng.integers(len(memory)))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        ci, cj, d = memory.pop()
        dr, dc = STEPS[d]
        ni, nj = ci + dr, cj + dc
        if state[ni, nj, VISITED]:
            continue
        state[ci, cj, WALL_UP + d] = 0
        state[ni, nj, WALL_UP + OPPOSITE[d]] = 0
        visit(ni, nj)

    # Convert the wall-status grid into a standard maze matrix.
    maze = np.full((rows, cols), WALL, dtype=np.int32)
    for ci in range(cell_rows):
        for cj in range(cell_cols):
            r, c = 2 * ci + 1, 2 * cj + 1
            maze[r, c] = PATH
            if cj + 1 < cell_cols and state[ci, cj, WALL_RIGHT] == 0:
                maze[r, c + 1] = PATH
            if ci + 1 < cell_rows and state[ci, cj, WALL_DOWN] == 0:
                maze[r + 1, c] = PATH

    elapsed = time.perf_counter() - began
    end = (2 * (cell_rows - 1) + 1, 2 * (cell_cols - 1) + 1)
    return {
        "maze_matrix": maze,
        "start_point": [2 * si + 1, 2 * sj + 1],
        "end_point": [int(end[0]), int(end[1])],
        "generation_time": elapsed,
    }
