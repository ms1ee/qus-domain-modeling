"""Prim-based maze generation.

Each cell carries a depth-5 vector: [visited, wall_N, wall_S, wall_W, wall_E].
A frontier list (``memory``) holds candidate walls; a random wall is taken
from it and, if the cell on the other side is unvisited, the wall is opened.
The wall-status matrix is finally converted to the standard maze format
(cells at odd-odd positions, passages and walls in between).
"""

from typing import Optional, Sequence

import numpy as np

# Directions in cell space: N, S, W, E
_DR = (-1, 1, 0, 0)
_DC = (0, 0, -1, 1)


def generate_prim_maze(
    rows: int,
    cols: int,
    start_point: Sequence[int],
    rng: Optional[np.random.Generator] = None,
) -> np.ndarray:
    """Generate a perfect maze with Prim's algorithm.

    Args:
        rows: Matrix rows (must be odd and >= 3).
        cols: Matrix columns (must be odd and >= 3).
        start_point: Matrix coordinate [row, col] of an odd-odd cell.
        rng: Optional numpy random generator.

    Returns:
        uint8 maze matrix with values 0 (path) and 1 (wall).
    """
    if rng is None:
        rng = np.random.default_rng()

    cell_rows = (rows - 1) // 2
    cell_cols = (cols - 1) // 2

    # Depth-5 vector per cell: [visited, wall_N, wall_S, wall_W, wall_E]
    cell_info = np.zeros((cell_rows, cell_cols, 5), dtype=bool)
    cell_info[:, :, 1:] = True  # all walls initially closed

    si = int(start_point[0]) // 2
    sj = int(start_point[1]) // 2

    memory = []  # frontier walls as (cell_i, cell_j, direction)

    def mark(i: int, j: int) -> None:
        cell_info[i, j, 0] = True
        for d in range(4):
            ni, nj = i + _DR[d], j + _DC[d]
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not cell_info[ni, nj, 0]:
                memory.append((i, j, d))

    mark(si, sj)
    while memory:
        k = int(rng.integers(len(memory)))
        i, j, d = memory[k]
        memory[k] = memory[-1]
        memory.pop()
        ni, nj = i + _DR[d], j + _DC[d]
        if cell_info[ni, nj, 0]:
            continue
        cell_info[i, j, 1 + d] = False
        cell_info[ni, nj, 1 + (d ^ 1)] = False
        mark(ni, nj)

    # Convert wall-status matrix into the standard maze format.
    maze = np.ones((rows, cols), dtype=np.uint8)
    maze[1::2, 1::2] = 0
    for i in range(cell_rows):
        for j in range(cell_cols):
            for d in range(4):
                if not cell_info[i, j, 1 + d]:
                    maze[2 * i + 1 + _DR[d], 2 * j + 1 + _DC[d]] = 0
    return maze
