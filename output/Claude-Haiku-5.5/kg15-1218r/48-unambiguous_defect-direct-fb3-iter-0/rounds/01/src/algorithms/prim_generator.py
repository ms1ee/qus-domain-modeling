"""Randomised Prim maze generation.

The maze is tracked in a state vector of depth 5 for every cell:
  channel 0 - visited flag
  channel 1 - north wall present
  channel 2 - south wall present
  channel 3 - east wall present
  channel 4 - west wall present
The wall status is then converted to the standard maze matrix format.
"""

import numpy as np

from algorithms.common import DIRECTIONS

STATE_DEPTH = 5
CH_VISITED = 0
CH_NORTH = 1
CH_SOUTH = 2
CH_EAST = 3
CH_WEST = 4
CHANNEL_OF = {(-1, 0): CH_NORTH, (1, 0): CH_SOUTH, (0, 1): CH_EAST, (0, -1): CH_WEST}
OPPOSITE = {CH_NORTH: CH_SOUTH, CH_SOUTH: CH_NORTH, CH_EAST: CH_WEST, CH_WEST: CH_EAST}


def generate(rows, cols, start_cell, rng):
    """Generate a perfect maze with randomised Prim's algorithm.

    Parameters:
        rows, cols: number of cells per dimension.
        start_cell: (row, col) cell index where growth starts.
        rng: random.Random instance.

    Returns:
        dict with keys maze_matrix, maze_state (the depth-5 vector), memory.
    """
    state = np.zeros((rows, cols, STATE_DEPTH), dtype=np.uint8)
    state[:, :, CH_NORTH:] = 1  # every wall starts present
    memory = []
    frontier = []  # candidate edges (from_cell, to_cell)

    def add_frontier(cell):
        r, c = cell
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and state[nr, nc, CH_VISITED] == 0:
                frontier.append((cell, (nr, nc)))

    sr, sc = int(start_cell[0]), int(start_cell[1])
    state[sr, sc, CH_VISITED] = 1
    add_frontier((sr, sc))
    memory.append(("visit", (sr, sc)))

    while frontier:
        idx = rng.randrange(len(frontier))
        frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
        (fr, fc), (tr, tc) = frontier.pop()
        if state[tr, tc, CH_VISITED]:
            continue  # stale edge
        channel = CHANNEL_OF[(tr - fr, tc - fc)]
        state[fr, fc, channel] = 0
        state[tr, tc, OPPOSITE[channel]] = 0
        state[tr, tc, CH_VISITED] = 1
        memory.append(("carve", (fr, fc), (tr, tc)))
        add_frontier((tr, tc))

    maze_map = np.ones((2 * rows - 1, 2 * cols - 1), dtype=np.uint8)
    for r in range(rows):
        for c in range(cols):
            maze_map[2 * r, 2 * c] = 0
            if c + 1 < cols and state[r, c, CH_EAST] == 0:
                maze_map[2 * r, 2 * c + 1] = 0
            if r + 1 < rows and state[r, c, CH_SOUTH] == 0:
                maze_map[2 * r + 1, 2 * c] = 0

    return {"maze_matrix": maze_map, "maze_state": state, "memory": memory}
