"""PRIM maze generator.

Cells live at odd matrix coordinates (2i+1, 2j+1). Each cell keeps a visit
flag and the status of its four walls (north, south, west, east). Frontier
walls are kept in a memory list and selected randomly; a wall is opened when
its target cell is unvisited. Finally the wall-status structure is converted
into the standard 0/1 maze matrix.
"""

import random
import time

import numpy as np

from config import DEFAULT_PRIM_START, OPEN, WALL
from utils.grid import DIRECTIONS, as_point, bfs_distances, parse_size


def generate(size, start_point=None, seed=None):
    """Generate a maze with the PRIM algorithm.

    Args:
        size: int or (rows, cols) matrix dimensions.
        start_point: [row, col] starting position (default [1, 1]).
            Positions are snapped to the containing cell.
        seed: optional random seed.

    Returns:
        dict with maze_matrix (int32, 0=open, 1=wall), start_point,
        end_point (farthest reachable cell) and generation_time.
    """
    rows, cols = parse_size(size)
    if start_point is None:
        start_point = DEFAULT_PRIM_START
    start_r, start_c = as_point(start_point, (rows, cols), "start_point")

    t0 = time.perf_counter()
    rng = random.Random(seed)

    ch = (rows - 1) // 2
    cw = (cols - 1) // 2
    if ch < 1 or cw < 1:
        raise ValueError(f"maze size ({rows}, {cols}) is too small for PRIM generation")

    visited = np.zeros((ch, cw), dtype=bool)
    wall_state = np.ones((ch, cw, 4), dtype=bool)  # True = wall still present

    sr = max(0, min((start_r - 1) // 2, ch - 1))
    sc = max(0, min((start_c - 1) // 2, cw - 1))
    visited[sr, sc] = True

    memory = [(sr, sc, d) for d in range(4)]
    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        cr, cc, d = memory.pop()
        dr, dc = DIRECTIONS[d]
        nr, nc = cr + dr, cc + dc
        if not (0 <= nr < ch and 0 <= nc < cw) or visited[nr, nc]:
            continue
        visited[nr, nc] = True
        wall_state[cr, cc, d] = False
        wall_state[nr, nc, d ^ 1] = False  # opposite wall: N<->S, W<->E
        for d2 in range(4):
            memory.append((nr, nc, d2))

    # Convert wall-status structure into the standard maze matrix.
    maze_map = np.full((rows, cols), WALL, dtype=np.int32)
    for cr in range(ch):
        for cc in range(cw):
            maze_map[2 * cr + 1, 2 * cc + 1] = OPEN
            for d, (dr, dc) in enumerate(DIRECTIONS):
                if not wall_state[cr, cc, d]:
                    maze_map[2 * cr + 1 + dr, 2 * cc + 1 + dc] = OPEN

    start_out = [2 * sr + 1, 2 * sc + 1]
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
