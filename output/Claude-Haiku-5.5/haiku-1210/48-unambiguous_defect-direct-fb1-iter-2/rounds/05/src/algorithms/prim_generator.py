"""Prim-style randomized maze generation using a per-cell status vector.

Cells lie at even (row, col) indices; odd indices hold the walls between cells.
"""

import numpy as np

from algorithms.common import PATH, WALL

# Depth-5 status vector per cell: [visited, north wall, south wall, west wall, east wall]
CH_VISITED, CH_NORTH, CH_SOUTH, CH_WEST, CH_EAST = range(5)
DIRECTIONS = {
    CH_NORTH: (-2, 0),
    CH_SOUTH: (2, 0),
    CH_WEST: (0, -2),
    CH_EAST: (0, 2),
}
OPPOSITE = {CH_NORTH: CH_SOUTH, CH_SOUTH: CH_NORTH, CH_WEST: CH_EAST, CH_EAST: CH_WEST}


def _in_cell_grid(row, col, rows, cols):
    return 0 <= row < rows and 0 <= col < cols


def _add_frontier(state, row, col, rows, cols, frontier):
    """Push wall edges leaving (row, col) toward unvisited cells onto the frontier."""
    for ch, (dr, dc) in DIRECTIONS.items():
        nr, nc = row + dr, col + dc
        if _in_cell_grid(nr, nc, rows, cols) and not state[nr, nc, CH_VISITED]:
            frontier.append((row, col, ch))


def _status_to_maze(state, rows, cols):
    """Convert the wall-status vector matrix into the standard 0/1 maze matrix."""
    maze = np.full((rows, cols), WALL, dtype=np.uint8)
    for r in range(0, rows, 2):
        for c in range(0, cols, 2):
            if state[r, c, CH_VISITED]:
                maze[r, c] = PATH
                for ch, (dr, dc) in DIRECTIONS.items():
                    if state[r, c, ch] == 0:
                        maze[r + dr // 2, c + dc // 2] = PATH
    return maze


def generate_prim_maze(rows, cols, start_point, rng):
    """Generate a perfect maze with randomized Prim's algorithm.

    Args:
        rows, cols: odd dimensions >= 3.
        start_point: (row, col) cell start (even indices).
        rng: numpy random Generator.

    Returns:
        (maze_map, state): maze_map is the uint8 0/1 matrix; state is the
        (rows, cols, 5) uint8 vector matrix of visit flags and wall statuses.
    """
    state = np.zeros((rows, cols, 5), dtype=np.uint8)
    state[:, :, CH_NORTH:] = 1  # all walls present initially

    sr, sc = start_point
    state[sr, sc, CH_VISITED] = 1
    frontier = []  # memory: candidate wall edges (row, col, direction)
    _add_frontier(state, sr, sc, rows, cols, frontier)

    while frontier:
        idx = int(rng.integers(len(frontier)))
        frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
        row, col, ch = frontier.pop()
        dr, dc = DIRECTIONS[ch]
        nr, nc = row + dr, col + dc
        if state[nr, nc, CH_VISITED]:
            continue
        state[row, col, ch] = 0
        state[nr, nc, OPPOSITE[ch]] = 0
        state[nr, nc, CH_VISITED] = 1
        _add_frontier(state, nr, nc, rows, cols, frontier)

    maze = _status_to_maze(state, rows, cols)
    return maze, state
