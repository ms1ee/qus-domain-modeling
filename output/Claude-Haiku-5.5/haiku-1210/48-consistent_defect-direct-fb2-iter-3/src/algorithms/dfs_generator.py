"""Depth-first (recursive backtracker) maze generation.

The maze is built on a cell grid whose cells sit at even coordinates. Two
matrices of the maze size are used:
    maze_map   - the maze shape (1 = wall, 0 = path)
    maze_state - visit status of each position (1 = visited)
A ``memory`` stack records the DFS state; from the current cell a random
unvisited neighbour (two steps away) is chosen and the wall between the two
cells is opened. The result is a perfect maze: acyclic and connected from the
start cell.
"""

import time

import numpy as np

from config import DEFAULT_DFS_START, PATH, WALL
from utils.grid_utils import check_in_bounds, parse_point, parse_size

# Neighbouring cells are two positions apart in the matrix.
CELL_STEPS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate_dfs_maze(size, start_point=DEFAULT_DFS_START, seed=None):
    """Generate a maze with the DFS algorithm.

    Args:
        size: int or (rows, columns) maze dimensions (must be positive).
        start_point: [row, column] starting position. Positions that are not
            cell positions are snapped down to the enclosing cell.
        seed: optional random seed for reproducibility.

    Returns:
        dict with keys:
            maze_matrix  - numpy.ndarray, dtype uint8, values 0/1
            start_point  - [row, column] of the carving origin
            end_point    - [row, column] of the bottom-right cell
            generation_time - seconds spent generating

    Raises:
        ValueError: on invalid size or out-of-bounds start point.
    """
    rows, cols = parse_size(size)
    start = parse_point(start_point, "start_point")
    check_in_bounds(start, (rows, cols), "start_point")

    rng = np.random.default_rng(seed)
    began = time.perf_counter()

    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    cell_rows = (rows + 1) // 2
    cell_cols = (cols + 1) // 2
    origin = (
        min(start[0] // 2, cell_rows - 1) * 2,
        min(start[1] // 2, cell_cols - 1) * 2,
    )
    end = ((cell_rows - 1) * 2, (cell_cols - 1) * 2)

    maze_map[origin] = PATH
    maze_state[origin] = 1
    memory = [origin]

    while memory:
        r, c = memory[-1]
        options = []
        for dr, dc in CELL_STEPS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze_state[nr, nc] == 0:
                options.append((nr, nc, dr, dc))
        if not options:
            memory.pop()  # backtrack
            continue
        nr, nc, dr, dc = options[int(rng.integers(len(options)))]
        # Open the wall between the current cell and the chosen neighbour.
        maze_map[r + dr // 2, c + dc // 2] = PATH
        maze_map[nr, nc] = PATH
        maze_state[nr, nc] = 1
        memory.append((nr, nc))

    elapsed = time.perf_counter() - began
    return {
        "maze_matrix": maze_map,
        "start_point": [int(origin[0]), int(origin[1])],
        "end_point": [int(end[0]), int(end[1])],
        "generation_time": elapsed,
    }
