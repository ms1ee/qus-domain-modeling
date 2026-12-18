"""Prim's algorithm maze generation using a per-cell state vector."""

import time

import numpy as np

from algorithms.common import parse_point
from config import PATH, WALL

# Per-cell state vector of depth 5: [visited, up_wall, down_wall, left_wall, right_wall].
VISITED = 0
UP, DOWN, LEFT, RIGHT = 1, 2, 3, 4
DIRECTION_DELTAS = {UP: (-1, 0), DOWN: (1, 0), LEFT: (0, -1), RIGHT: (0, 1)}
OPPOSITE = {UP: DOWN, DOWN: UP, LEFT: RIGHT, RIGHT: LEFT}


def _push_walls(memory, row, col, rows, cols):
    """Add all in-bounds walls of cell (row, col) to the frontier list."""
    for direction, (dr, dc) in DIRECTION_DELTAS.items():
        if 0 <= row + dr < rows and 0 <= col + dc < cols:
            memory.append((row, col, direction))


def _wall_state_to_matrix(cell_state):
    """Convert the cell wall-state array into the standard maze matrix."""
    rows, cols = cell_state.shape[:2]
    maze = np.full((2 * rows + 1, 2 * cols + 1), WALL, dtype=np.uint8)
    for r in range(rows):
        for c in range(cols):
            maze[2 * r + 1, 2 * c + 1] = PATH
            for direction, (dr, dc) in DIRECTION_DELTAS.items():
                if not cell_state[r, c, direction]:
                    maze[2 * r + 1 + dr, 2 * c + 1 + dc] = PATH
    return maze


def generate_prim_maze(rows, cols, start_point=(0, 0), rng=None):
    """Generate a perfect maze with Prim's algorithm.

    Args:
        rows: number of cell rows (positive int).
        cols: number of cell columns (positive int).
        start_point: starting cell [row, col] in cell coordinates.
        rng: optional numpy.random.Generator.

    Returns:
        dict with maze_matrix (uint8 ndarray), start_point and end_point
        (matrix coordinates), and generation_time (seconds).

    Raises:
        ValueError for invalid dimensions or start coordinates.
    """
    if isinstance(rows, bool) or isinstance(cols, bool):
        raise ValueError("rows and cols must be integers")
    if rows < 1 or cols < 1:
        raise ValueError(f"rows and cols must be positive, got {rows}x{cols}")
    sr, sc = parse_point(start_point, (rows, cols), "start_point")
    rng = rng if rng is not None else np.random.default_rng()

    t0 = time.perf_counter()
    # True means wall (or unvisited for index 0).
    cell_state = np.ones((rows, cols, 5), dtype=bool)
    cell_state[sr, sc, VISITED] = True
    # memory: frontier list of candidate walls (row, col, direction).
    memory = []
    _push_walls(memory, sr, sc, rows, cols)

    while memory:
        idx = int(rng.integers(len(memory)))
        memory[idx], memory[-1] = memory[-1], memory[idx]
        r, c, direction = memory.pop()
        dr, dc = DIRECTION_DELTAS[direction]
        nr, nc = r + dr, c + dc
        if cell_state[nr, nc, VISITED]:
            continue
        cell_state[r, c, direction] = False
        cell_state[nr, nc, OPPOSITE[direction]] = False
        cell_state[nr, nc, VISITED] = True
        _push_walls(memory, nr, nc, rows, cols)

    maze = _wall_state_to_matrix(cell_state)
    elapsed = time.perf_counter() - t0
    return {
        "maze_matrix": maze,
        "start_point": [2 * sr + 1, 2 * sc + 1],
        "end_point": [2 * rows - 1, 2 * cols - 1],
        "generation_time": elapsed,
    }
