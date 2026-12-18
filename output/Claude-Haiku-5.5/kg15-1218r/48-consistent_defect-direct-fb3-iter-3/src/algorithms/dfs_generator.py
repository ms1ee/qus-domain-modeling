"""Depth-first search (recursive backtracker) maze generator.

The generator works on a grid of cells of the requested size. Every cell
is carved into the final matrix at odd coordinates, and the walls between
cells live at even coordinates. The resulting matrix has shape
(2*rows+1, 2*cols+1) with 0 for paths and 1 for walls.
"""

import random
import time

import numpy as np

from .common import DIRECTIONS, normalize_size, to_point

DEFAULT_START = (0, 0)


def generate_dfs_maze(size, start_point=None, seed=None):
    """Generate a perfect (acyclic, connected) maze with DFS.

    Args:
        size: int or (rows, cols) number of cells.
        start_point: [row, col] cell index to start carving from (default [0, 0]).
        seed: optional random seed for reproducibility.

    Returns:
        dict with keys maze_matrix (uint8 ndarray), start_point (matrix
        coordinates), end_point (matrix coordinates of bottom-right cell),
        and generation_time (seconds).

    Raises:
        ValueError for invalid size or out-of-bounds start point.
    """
    rows, cols = normalize_size(size)
    start = DEFAULT_START if start_point is None else to_point(start_point, "start_point")
    if not (0 <= start[0] < rows and 0 <= start[1] < cols):
        raise ValueError(
            f"start_point {list(start)} is out of bounds for a {rows}x{cols} cell grid"
        )

    began = time.perf_counter()
    rng = random.Random(seed)

    # maze_map: wall/path matrix; maze_state: visit status of each cell.
    maze_map = np.ones((2 * rows + 1, 2 * cols + 1), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    # memory: DFS stack of visited cells that may still expand.
    memory = [start]
    maze_state[start] = 1
    maze_map[2 * start[0] + 1, 2 * start[1] + 1] = 0

    while memory:
        r, c = memory[-1]
        options = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze_state[nr, nc] == 0:
                options.append((nr, nc, dr, dc))
        if not options:
            memory.pop()
            continue
        nr, nc, dr, dc = options[rng.randrange(len(options))]
        maze_map[2 * r + 1 + dr, 2 * c + 1 + dc] = 0
        maze_map[2 * nr + 1, 2 * nc + 1] = 0
        maze_state[nr, nc] = 1
        memory.append((nr, nc))

    elapsed = time.perf_counter() - began
    return {
        "maze_matrix": maze_map,
        "start_point": [2 * start[0] + 1, 2 * start[1] + 1],
        "end_point": [2 * rows - 1, 2 * cols - 1],
        "generation_time": elapsed,
    }
