"""PRIM maze generation.

Each lattice cell (at odd row/column indices of the output matrix) is stored
as a vector of depth 5: index 0 is the visit flag, indices 1-4 are the wall
statuses (up, down, left, right). Walls are kept in a frontier list (memory)
and opened in random order, which yields a spanning tree (acyclic, connected).
"""

import random
import time

import numpy as np

from algorithms.common import farthest_point, normalize_point, normalize_size
from config import DEFAULT_PRIM_START, MIN_MAZE_SIZE, PATH_VALUE, WALL_VALUE

# up, down, left, right; wall index in the cell vector is 1 + direction index.
_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))
_VISIT = 0


def generate_prim_maze(size, start_point=DEFAULT_PRIM_START, seed=None):
    """Generate a maze with the PRIM algorithm.

    Args:
        size: int or (rows, cols).
        start_point: [row, col] starting cell. Positions are snapped to the
            nearest lattice cell (odd indices).
        seed: optional random seed.

    Returns:
        dict with keys maze_matrix (int32, 0=path, 1=wall), start_point,
        end_point, generation_time, algorithm, size, opened_walls.

    Raises:
        TypeError / ValueError for invalid size or start point.
    """
    rows, cols = normalize_size(size)
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        raise ValueError(f"maze size must be at least {MIN_MAZE_SIZE}x{MIN_MAZE_SIZE}")
    s_row, s_col = normalize_point(start_point, (rows, cols), "start_point")

    cell_rows = (rows - 1) // 2
    cell_cols = (cols - 1) // 2
    start_cell = (
        min(max((s_row - 1) // 2, 0), cell_rows - 1),
        min(max((s_col - 1) // 2, 0), cell_cols - 1),
    )

    begin = time.perf_counter()
    rng = random.Random(seed)

    # Cell vectors: [visited, wall_up, wall_down, wall_left, wall_right]
    cells = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
    cells[:, :, 1:] = 1  # all walls present initially

    memory = []  # frontier of candidate walls: (row, col, direction)
    opened_walls = []

    def push_walls(c_row, c_col):
        for d, (d_row, d_col) in enumerate(_DIRS):
            n_row, n_col = c_row + d_row, c_col + d_col
            if 0 <= n_row < cell_rows and 0 <= n_col < cell_cols:
                memory.append((c_row, c_col, d))

    cells[start_cell[0], start_cell[1], _VISIT] = 1
    push_walls(*start_cell)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        c_row, c_col, d = memory.pop()
        d_row, d_col = _DIRS[d]
        n_row, n_col = c_row + d_row, c_col + d_col
        if cells[n_row, n_col, _VISIT]:
            continue  # neighbour already in the maze; keep wall
        cells[c_row, c_col, 1 + d] = 0
        cells[n_row, n_col, 1 + (d ^ 1)] = 0  # opposite direction
        opened_walls.append(((c_row, c_col), (n_row, n_col)))
        cells[n_row, n_col, _VISIT] = 1
        push_walls(n_row, n_col)

    # Convert the cell/wall representation into the standard maze matrix.
    maze = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
    for i in range(cell_rows):
        for j in range(cell_cols):
            if cells[i, j, _VISIT]:
                maze[2 * i + 1, 2 * j + 1] = PATH_VALUE
    for (c_row, c_col), (n_row, n_col) in opened_walls:
        maze[c_row + n_row + 1, c_col + n_col + 1] = PATH_VALUE

    start = (2 * start_cell[0] + 1, 2 * start_cell[1] + 1)
    end = farthest_point(maze, start)
    elapsed = time.perf_counter() - begin

    return {
        "maze_matrix": maze,
        "start_point": [start[0], start[1]],
        "end_point": [end[0], end[1]],
        "generation_time": elapsed,
        "algorithm": "prim",
        "size": [rows, cols],
        "opened_walls": len(opened_walls),
    }
