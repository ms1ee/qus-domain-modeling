"""Depth-first-search (recursive backtracker) maze generation."""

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

# Cells of the DFS maze sit on even indices, starting from [0, 0].
CELL_OFFSET = 0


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


def generate_dfs_maze(size, start_point=None, seed=None):
    """Generate an acyclic, connected maze using DFS.

    Args:
        size: maze dimensions (int or (rows, cols)).
        start_point: [row, col] of the starting point (default [0, 0]). A requested
            point is honored when it can be attached to the maze; otherwise the
            nearest lattice cell is used.
        seed: optional random seed for reproducibility.

    Returns:
        dict with maze_map (uint8, 1 = path, 0 = wall), maze_state (cell visit
        status), maze_matrix (same as maze_map), start_point, end_point and
        generation_time (seconds).
    """
    rows, cols = validate_size(size)
    n_r, n_c = lattice_counts(rows, cols, CELL_OFFSET)
    default_start = CONFIG.get("default_dfs_start", [0, 0])
    start_cell = resolve_cell_start(start_point, rows, cols, CELL_OFFSET, default_start, n_r, n_c)

    rng = random.Random(seed)
    began = time.perf_counter()

    maze_map = np.zeros((rows, cols), dtype=np.uint8)      # maze shape
    maze_state = np.zeros((n_r, n_c), dtype=np.uint8)      # visit status per cell
    depth = np.zeros((n_r, n_c), dtype=np.int64)           # tree depth from root
    memory = [start_cell]                                   # DFS stack of states

    maze_state[start_cell] = 1
    sr, sc = cell_to_position(start_cell, CELL_OFFSET)
    maze_map[sr, sc] = 1

    while memory:
        ci, cj = memory[-1]
        candidates = []
        for di, dj in DIRECTIONS:
            ni, nj = ci + di, cj + dj
            if 0 <= ni < n_r and 0 <= nj < n_c and maze_state[ni, nj] == 0:
                candidates.append((ni, nj))
        if not candidates:
            memory.pop()  # backtrack
            continue

        ni, nj = candidates[rng.randrange(len(candidates))]
        maze_state[ni, nj] = 1
        depth[ni, nj] = depth[ci, cj] + 1

        pr, pc = cell_to_position((ci, cj), CELL_OFFSET)
        qr, qc = cell_to_position((ni, nj), CELL_OFFSET)
        maze_map[qr, qc] = 1
        maze_map[(pr + qr) // 2, (pc + qc) // 2] = 1  # open the passage between cells
        memory.append((ni, nj))

    elapsed = time.perf_counter() - began

    output_start = [int(sr), int(sc)]
    if start_point is not None:
        requested = to_point(start_point, "start_point")
        if _attach_start_point(maze_map, requested):
            output_start = [requested[0], requested[1]]

    end_cell = farthest_cell(depth)
    er, ec = cell_to_position(end_cell, CELL_OFFSET)
    return {
        "maze_map": maze_map,
        "maze_state": maze_state,
        "maze_matrix": maze_map,
        "start_point": output_start,
        "end_point": [int(er), int(ec)],
        "generation_time": float(elapsed),
    }
