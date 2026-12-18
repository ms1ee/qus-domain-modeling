"""DFS (recursive backtracker) maze generation.

The maze is built on a lattice of cells located at even row/column indices.
Odd-indexed positions between two lattice cells are passages that are carved
when the DFS moves between those cells. The resulting maze is a spanning tree
of the lattice, hence acyclic and connected.
"""

import random
import time

import numpy as np

from algorithms.common import farthest_point, normalize_point, normalize_size
from config import DEFAULT_DFS_START, MIN_MAZE_SIZE, PATH_VALUE, WALL_VALUE

# Two-step moves between lattice cells (up, down, left, right).
_STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_dfs_maze(size, start_point=DEFAULT_DFS_START, seed=None):
    """Generate a maze with iterative DFS.

    Args:
        size: int or (rows, cols).
        start_point: [row, col] starting position. Positions off the cell
            lattice are snapped down to the nearest lattice cell.
        seed: optional random seed for reproducible mazes.

    Returns:
        dict with keys maze_matrix (uint8, 0=path, 1=wall), start_point,
        end_point, generation_time, algorithm, size.

    Raises:
        TypeError / ValueError for invalid size or start point.
    """
    rows, cols = normalize_size(size)
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        raise ValueError(f"maze size must be at least {MIN_MAZE_SIZE}x{MIN_MAZE_SIZE}")
    s_row, s_col = normalize_point(start_point, (rows, cols), "start_point")
    s_row -= s_row % 2
    s_col -= s_col % 2

    begin = time.perf_counter()
    rng = random.Random(seed)

    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)  # visit status

    memory = [(s_row, s_col)]  # DFS stack of states
    maze_state[s_row, s_col] = 1
    maze_map[s_row, s_col] = PATH_VALUE

    while memory:
        c_row, c_col = memory[-1]
        options = []
        for d_row, d_col in _STEPS:
            n_row, n_col = c_row + 2 * d_row, c_col + 2 * d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and maze_state[n_row, n_col] == 0:
                options.append((d_row, d_col))
        if not options:
            memory.pop()  # backtrack
            continue
        d_row, d_col = rng.choice(options)
        n_row, n_col = c_row + 2 * d_row, c_col + 2 * d_col
        maze_map[c_row + d_row, c_col + d_col] = PATH_VALUE  # carve passage
        maze_map[n_row, n_col] = PATH_VALUE
        maze_state[n_row, n_col] = 1
        memory.append((n_row, n_col))

    start = (s_row, s_col)
    end = farthest_point(maze_map, start)
    elapsed = time.perf_counter() - begin

    return {
        "maze_matrix": maze_map,
        "start_point": [s_row, s_col],
        "end_point": [end[0], end[1]],
        "generation_time": elapsed,
        "algorithm": "dfs",
        "size": [rows, cols],
    }
