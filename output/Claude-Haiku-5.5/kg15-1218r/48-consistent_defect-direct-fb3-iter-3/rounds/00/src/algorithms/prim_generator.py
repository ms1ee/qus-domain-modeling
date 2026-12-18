"""Prim-style maze generator.

Each cell keeps a visit flag and the open/closed status of its four walls
(top, bottom, left, right). Frontier walls are stored in a memory list and
one is chosen at random at each step; opening a wall to an unvisited cell
visits that cell and adds its walls to the frontier. Because every
unvisited cell adjacent to the visited region is reachable through a frontier
wall, the resulting maze is connected and acyclic.
"""

import random
import time

import numpy as np

from .common import normalize_size, to_point

# Direction index: 0 top, 1 bottom, 2 left, 3 right.
DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))
OPPOSITE = (1, 0, 3, 2)


def generate_prim_maze(size, start_point=None, seed=None):
    """Generate a perfect maze with the Prim-style frontier algorithm.

    Args:
        size: int or (rows, cols) number of cells.
        start_point: [row, col] cell index to start from. Default is [1, 1]
            when the grid has at least 2x2 cells, otherwise [0, 0].
        seed: optional random seed for reproducibility.

    Returns:
        dict with maze_matrix (int32 ndarray of 0/1), start_point and
        end_point in matrix coordinates, generation_time (seconds) and
        opened_walls (number of removed walls).

    Raises:
        ValueError for invalid size or out-of-bounds start point.
    """
    rows, cols = normalize_size(size)
    if start_point is None:
        start = (1, 1) if rows > 1 and cols > 1 else (0, 0)
    else:
        start = to_point(start_point, "start_point")
    if not (0 <= start[0] < rows and 0 <= start[1] < cols):
        raise ValueError(
            f"start_point {list(start)} is out of bounds for a {rows}x{cols} cell grid"
        )

    began = time.perf_counter()
    rng = random.Random(seed)

    visited = np.zeros((rows, cols), dtype=bool)
    # wall_state[r, c, d] == 1 means the wall in direction d is still closed.
    wall_state = np.ones((rows, cols, 4), dtype=np.uint8)
    memory = []   # frontier walls as (row, col, direction)
    opened = []   # walls that were opened

    def add_frontier(r, c):
        for d, (dr, dc) in enumerate(DIRS):
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols:
                memory.append((r, c, d))

    visited[start] = True
    add_frontier(start[0], start[1])

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        r, c, d = memory.pop()
        dr, dc = DIRS[d]
        nr, nc = r + dr, c + dc
        if visited[nr, nc]:
            continue
        wall_state[r, c, d] = 0
        wall_state[nr, nc, OPPOSITE[d]] = 0
        opened.append((r, c, d))
        visited[nr, nc] = True
        add_frontier(nr, nc)

    # Convert the cell wall-state representation into the standard matrix.
    maze = np.ones((2 * rows + 1, 2 * cols + 1), dtype=np.int32)
    for r in range(rows):
        for c in range(cols):
            maze[2 * r + 1, 2 * c + 1] = 0
    for r, c, d in opened:
        dr, dc = DIRS[d]
        maze[2 * r + 1 + dr, 2 * c + 1 + dc] = 0

    elapsed = time.perf_counter() - began
    return {
        "maze_matrix": maze,
        "start_point": [2 * start[0] + 1, 2 * start[1] + 1],
        "end_point": [2 * rows - 1, 2 * cols - 1],
        "generation_time": elapsed,
        "opened_walls": len(opened),
    }
