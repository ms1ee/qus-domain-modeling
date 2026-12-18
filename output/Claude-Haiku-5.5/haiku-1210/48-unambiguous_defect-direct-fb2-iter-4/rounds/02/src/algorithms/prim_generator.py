"""Prim's algorithm maze generation.

The wall state is stored in a vector of depth 5 for every cell:
    channel 0: visited flag
    channel 1: north wall present (1) / removed (0)
    channel 2: south wall present (1) / removed (0)
    channel 3: west wall present (1) / removed (0)
    channel 4: east wall present (1) / removed (0)
"""

from typing import Dict, List, Tuple

import numpy as np

# direction index d -> (dr, dc); opposite direction is d ^ 1
DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def _push_frontier(frontier: List[Tuple[int, int, int]], state: np.ndarray,
                   ci: int, cj: int) -> None:
    """Add wall edges of cell (ci, cj) that lead to unvisited cells."""
    cell_rows, cell_cols = state.shape[0], state.shape[1]
    for d, (dr, dc) in enumerate(DIRS):
        ni, nj = ci + dr, cj + dc
        if 0 <= ni < cell_rows and 0 <= nj < cell_cols and state[ni, nj, 0] == 0:
            frontier.append((ci, cj, d))


def walls_to_matrix(state: np.ndarray) -> np.ndarray:
    """Convert the (rows, cols, 5) wall state into a 0/1 maze matrix."""
    cell_rows, cell_cols = state.shape[0], state.shape[1]
    height = 2 * cell_rows - 1
    width = 2 * cell_cols - 1
    maze = np.ones((height, width), dtype=np.uint8)
    maze[0::2, 0::2] = 0  # all cells are open
    # east passages: between (i, j) and (i, j+1)
    maze[0::2, 1::2] = np.where(state[:, :-1, 4] == 0, 0, 1).astype(np.uint8)
    # south passages: between (i, j) and (i+1, j)
    maze[1::2, 0::2] = np.where(state[:-1, :, 2] == 0, 0, 1).astype(np.uint8)
    return maze


def generate_prim_maze(cell_rows: int, cell_cols: int, start_cell: Tuple[int, int],
                       rng: np.random.Generator) -> Tuple[np.ndarray, Dict[str, int]]:
    """Generate a maze with Prim's algorithm.

    Returns:
        (maze_matrix, stats) with maze_matrix of dtype uint8 and values 0/1.
    """
    state = np.zeros((cell_rows, cell_cols, 5), dtype=np.uint8)
    state[:, :, 1:] = 1  # all walls present initially

    si, sj = int(start_cell[0]), int(start_cell[1])
    state[si, sj, 0] = 1
    frontier: List[Tuple[int, int, int]] = []  # memory of candidate wall edges
    _push_frontier(frontier, state, si, sj)
    peak = len(frontier)
    carved = 0

    while frontier:
        idx = int(rng.integers(len(frontier)))
        frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
        ci, cj, d = frontier.pop()
        dr, dc = DIRS[d]
        ni, nj = ci + dr, cj + dc
        if state[ni, nj, 0]:
            continue
        state[ci, cj, 1 + d] = 0
        state[ni, nj, 1 + (d ^ 1)] = 0
        state[ni, nj, 0] = 1
        carved += 1
        _push_frontier(frontier, state, ni, nj)
        peak = max(peak, len(frontier))

    return walls_to_matrix(state), {"frontier_peak": peak, "carve_steps": carved}
