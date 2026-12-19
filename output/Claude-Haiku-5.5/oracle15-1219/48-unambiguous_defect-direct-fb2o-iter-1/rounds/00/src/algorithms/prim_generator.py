"""Prim's algorithm based maze generation."""

import numpy as np

DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))  # N, E, S, W
OPPOSITE = (2, 3, 0, 1)
STATE_DEPTH = 5  # channel 0: visited flag; channels 1-4: wall status N, E, S, W


def _push_frontier(state, r, c, rows, cols, memory):
    """Add frontier edges from cell (r, c) to unvisited neighbouring cells."""
    for d, (dr, dc) in enumerate(DIRECTIONS):
        nr, nc = r + 2 * dr, c + 2 * dc
        if 0 <= nr < rows and 0 <= nc < cols and not state[nr, nc, 0]:
            memory.append((r, c, d))


def generate(rows, cols, start_point, rng):
    """Generate a perfect maze with randomised Prim's algorithm.

    Args:
        rows: Number of rows of the maze matrix.
        cols: Number of columns of the maze matrix.
        start_point: [row, col] cell position (both indices must be even).
        rng: numpy random Generator.

    Returns:
        numpy.ndarray (uint8) of shape (rows, cols); 1 = wall, 0 = path.
    """
    # Vector of depth 5 per cell: visit flag and four wall statuses.
    state = np.zeros((rows, cols, STATE_DEPTH), dtype=bool)
    state[:, :, 1:] = True  # all walls present initially

    sr, sc = int(start_point[0]), int(start_point[1])
    state[sr, sc, 0] = True
    memory = []  # frontier edges (cell_r, cell_c, direction)
    _push_frontier(state, sr, sc, rows, cols, memory)

    while memory:
        index = int(rng.integers(len(memory)))
        memory[index], memory[-1] = memory[-1], memory[index]
        r, c, d = memory.pop()
        dr, dc = DIRECTIONS[d]
        nr, nc = r + 2 * dr, c + 2 * dc
        if state[nr, nc, 0]:
            continue
        state[r, c, 1 + d] = False
        state[nr, nc, 1 + OPPOSITE[d]] = False
        state[nr, nc, 0] = True
        _push_frontier(state, nr, nc, rows, cols, memory)

    # Convert the wall-status vector into the standard maze matrix.
    maze = np.ones((rows, cols), dtype=np.uint8)
    for r in range(0, rows, 2):
        for c in range(0, cols, 2):
            maze[r, c] = 0
            for d in (1, 2):  # east and south passages only (avoids duplicates)
                if not state[r, c, 1 + d]:
                    dr, dc = DIRECTIONS[d]
                    maze[r + dr, c + dc] = 0
    return maze
