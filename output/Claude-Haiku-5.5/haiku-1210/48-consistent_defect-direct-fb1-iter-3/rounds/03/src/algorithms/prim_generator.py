"""Prim-style maze generation based on a per-cell wall-status vector."""

import random
import time

import numpy as np

from algorithms.common import (
    cell_to_position,
    farthest_cell,
    lattice_counts,
    open_neighbors,
    resolve_cell_start,
    to_point,
    validate_size,
)
from config import CONFIG, DIRECTIONS

# Cells of the Prim maze sit on odd indices, starting from [1, 1].
CELL_OFFSET = 1

# Cell vector layout (depth 3 along the last axis is replaced by 5 entries):
#   index 0: visited flag
#   index 1: north wall (1 = present, 0 = opened)
#   index 2: south wall
#   index 3: west wall
#   index 4: east wall
VISITED = 0


def _wall_entries(cell, cell_info, n_r, n_c):
    """Return walls (cell, direction index) leading from ``cell`` to unvisited neighbours."""
    entries = []
    ci, cj = cell
    for k, (di, dj) in enumerate(DIRECTIONS):
        ni, nj = ci + di, cj + dj
        if 0 <= ni < n_r and 0 <= nj < n_c and not cell_info[ni, nj, VISITED]:
            entries.append(((ci, cj), k))
    return entries


def _attach_start_point(maze, point):
    """Make ``point`` an open cell by attaching it as a leaf to the existing maze.

    Only succeeds when the point has exactly one open neighbour, so the tree stays
    acyclic and connected. Returns True on success.
    """
    r, c = point
    if maze[r, c] != 0:
        return True
    neighbours = list(open_neighbors(maze, (r, c)))
    if len(neighbours) != 1:
        return False
    maze[r, c] = 1
    return True


def generate_prim_maze(size, start_point=None, seed=None):
    """Generate a connected, acyclic maze using randomized Prim's algorithm.

    Args:
        size: maze dimensions (int or (rows, cols)).
        start_point: [row, col] of the starting point (default [1, 1]). A requested
            point is honored when it can be attached to the maze; otherwise the
            nearest lattice cell is used.
        seed: optional random seed for reproducibility.

    Returns:
        dict with maze_matrix (int32, 1 = path, 0 = wall), start_point,
        end_point and generation_time (seconds). memory holds opened walls.
    """
    rows, cols = validate_size(size)
    n_r, n_c = lattice_counts(rows, cols, CELL_OFFSET)
    default_start = CONFIG.get("default_prim_start", [1, 1])
    start_cell = resolve_cell_start(start_point, rows, cols, CELL_OFFSET, default_start, n_r, n_c)

    rng = random.Random(seed)
    began = time.perf_counter()

    cell_info = np.zeros((n_r, n_c, 5), dtype=np.uint8)
    cell_info[:, :, 1:] = 1  # all four walls present initially
    depth = np.zeros((n_r, n_c), dtype=np.int64)
    memory = []  # opened walls: (cell_a, cell_b)

    cell_info[start_cell[0], start_cell[1], VISITED] = 1
    frontier = _wall_entries(start_cell, cell_info, n_r, n_c)

    while frontier:
        idx = rng.randrange(len(frontier))
        frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
        (ci, cj), k = frontier.pop()
        di, dj = DIRECTIONS[k]
        ni, nj = ci + di, cj + dj
        if cell_info[ni, nj, VISITED]:
            continue  # wall leads to an already visited cell

        cell_info[ci, cj, k + 1] = 0               # open wall on this side
        cell_info[ni, nj, (k ^ 1) + 1] = 0        # and on the opposite side
        cell_info[ni, nj, VISITED] = 1
        depth[ni, nj] = depth[ci, cj] + 1
        memory.append(((ci, cj), (ni, nj)))
        frontier.extend(_wall_entries((ni, nj), cell_info, n_r, n_c))

    # Convert the wall-status structure into the standard maze matrix.
    maze_matrix = np.zeros((rows, cols), dtype=np.int32)
    for i in range(n_r):
        for j in range(n_c):
            pr, pc = cell_to_position((i, j), CELL_OFFSET)
            maze_matrix[pr, pc] = 1
            if j + 1 < n_c and cell_info[i, j, 4] == 0:   # east wall opened
                maze_matrix[pr, pc + 1] = 1
            if i + 1 < n_r and cell_info[i, j, 2] == 0:   # south wall opened
                maze_matrix[pr + 1, pc] = 1

    elapsed = time.perf_counter() - began

    sr, sc = cell_to_position(start_cell, CELL_OFFSET)
    output_start = [int(sr), int(sc)]
    if start_point is not None:
        requested = to_point(start_point, "start_point")
        if _attach_start_point(maze_matrix, requested):
            output_start = [requested[0], requested[1]]

    end_cell = farthest_cell(depth)
    er, ec = cell_to_position(end_cell, CELL_OFFSET)
    return {
        "maze_matrix": maze_matrix,
        "start_point": output_start,
        "end_point": [int(er), int(ec)],
        "generation_time": float(elapsed),
        "opened_walls": len(memory),
    }
