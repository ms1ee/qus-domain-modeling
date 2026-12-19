"""Depth-first (recursive backtracker) maze generator.

Cells live at even matrix coordinates (2i, 2j); passages are carved at the
midpoints between neighbouring cells. The result is a spanning tree, i.e.
acyclic and connected over all cells.
"""

import random
import time

import numpy as np

from config import DEFAULT_DFS_START, OPEN, WALL
from utils.grid import DIRECTIONS, as_point, bfs_distances, parse_size


def generate(size, start_point=None, seed=None):
    """Generate a maze with the DFS algorithm.

    Args:
        size: int or (rows, cols) matrix dimensions.
        start_point: [row, col] starting position (default [0, 0]).
            Positions are snapped to the containing cell.
        seed: optional random seed.

    Returns:
        dict with maze_matrix (uint8, 0=open, 1=wall), start_point,
        end_point (farthest reachable cell) and generation_time.
    """
    rows, cols = parse_size(size)
    if start_point is None:
        start_point = DEFAULT_DFS_START
    start_r, start_c = as_point(start_point, (rows, cols), "start_point")

    t0 = time.perf_counter()
    rng = random.Random(seed)

    cell_rows = (rows + 1) // 2
    cell_cols = (cols + 1) // 2

    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

    start_cell = (min(start_r // 2, cell_rows - 1), min(start_c // 2, cell_cols - 1))
    maze_state[start_cell] = 1
    maze_map[2 * start_cell[0], 2 * start_cell[1]] = OPEN

    memory = [start_cell]
    while memory:
        cr, cc = memory[-1]
        unvisited = []
        for dr, dc in DIRECTIONS:
            nr, nc = cr + dr, cc + dc
            if 0 <= nr < cell_rows and 0 <= nc < cell_cols and maze_state[nr, nc] == 0:
                unvisited.append((nr, nc))
        if not unvisited:
            memory.pop()  # backtrack
            continue
        nr, nc = rng.choice(unvisited)
        maze_state[nr, nc] = 1
        maze_map[cr + nr, cc + nc] = OPEN  # passage between the two cells
        maze_map[2 * nr, 2 * nc] = OPEN
        memory.append((nr, nc))

    start_out = [2 * start_cell[0], 2 * start_cell[1]]
    distances = bfs_distances(maze_map == OPEN, start_out)
    far = max(distances, key=distances.get)
    end_out = [int(far[0]), int(far[1])]

    elapsed = time.perf_counter() - t0
    return {
        "maze_matrix": maze_map,
        "start_point": start_out,
        "end_point": end_out,
        "generation_time": float(elapsed),
    }
