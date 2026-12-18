"""Prim's algorithm maze generation.

Each lattice cell keeps a vector of depth 5: [visited flag, up wall, down wall,
left wall, right wall]. Wall candidates are recorded in a `memory` list; a
random candidate is picked, and if it leads to an unvisited lattice node the
wall is opened and the new node's walls become candidates. The opened walls
form a spanning tree of the lattice, which is then converted into the standard
0/1 maze format.
"""

import random
from typing import List, Optional, Tuple

import numpy as np

from config import DIRECTIONS, PATH_VALUE, WALL_VALUE


def _add_frontier(memory: List[Tuple[int, int, int]], cell_info: np.ndarray,
                  row: int, col: int) -> None:
    """Record walls of a visited cell that lead to unvisited lattice nodes."""
    rows, cols = cell_info.shape[0], cell_info.shape[1]
    for d_idx, (d_row, d_col) in enumerate(DIRECTIONS):
        n_row, n_col = row + 2 * d_row, col + 2 * d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and not cell_info[n_row, n_col, 0]:
            memory.append((row, col, d_idx))


def generate_prim_maze(
    rows: int,
    cols: int,
    start: Tuple[int, int],
    rng: Optional[random.Random] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """Generate a maze with Prim's algorithm.

    Args:
        rows: Number of rows of the maze.
        cols: Number of columns of the maze.
        start: Starting [row, column] node (already validated to be in bounds).
        rng: Optional random generator for reproducibility.

    Returns:
        (maze_map, cell_info):
            maze_map: int32 matrix of shape (rows, cols) with 0 (path) / 1 (wall).
            cell_info: bool array of shape (rows, cols, 5) holding the visit flag
                and the status of the four walls (True = wall still closed).
    """
    if rng is None:
        rng = random.Random()

    cell_info = np.zeros((rows, cols, 5), dtype=bool)
    cell_info[:, :, 1:] = True  # all walls closed initially

    s_row, s_col = start
    cell_info[s_row, s_col, 0] = True
    memory: List[Tuple[int, int, int]] = []
    _add_frontier(memory, cell_info, s_row, s_col)

    while memory:
        idx = rng.randrange(len(memory))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        row, col, d_idx = memory.pop()
        d_row, d_col = DIRECTIONS[d_idx]
        n_row, n_col = row + 2 * d_row, col + 2 * d_col
        if not (0 <= n_row < rows and 0 <= n_col < cols) or cell_info[n_row, n_col, 0]:
            continue
        # Open the wall in both directions and mark the new node visited.
        cell_info[row, col, d_idx + 1] = False
        cell_info[n_row, n_col, (d_idx ^ 1) + 1] = False
        cell_info[n_row, n_col, 0] = True
        _add_frontier(memory, cell_info, n_row, n_col)

    # Convert the wall-status structure into the standard maze format.
    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
    visited = cell_info[:, :, 0]
    maze_map[visited] = PATH_VALUE
    for d_idx, (d_row, d_col) in enumerate(DIRECTIONS):
        open_mask = visited & ~cell_info[:, :, d_idx + 1]
        r_idx, c_idx = np.nonzero(open_mask)
        maze_map[r_idx + d_row, c_idx + d_col] = PATH_VALUE

    return maze_map, cell_info
