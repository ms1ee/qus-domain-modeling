"""Prim's algorithm based maze generation using a per-cell wall-status structure."""

import random
from typing import List, Optional, Tuple

import numpy as np

# Direction index: 0 north, 1 south, 2 west, 3 east.
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
OPPOSITE: Tuple[int, int, int, int] = (1, 0, 3, 2)
# cell_info depth-5 vector: [visited, north_wall, south_wall, west_wall, east_wall]
CHANNEL_VISITED = 0


def _add_frontier(cell_info: np.ndarray, memory: List[Tuple[int, int, int]],
                  r: int, c: int) -> None:
    """Push every wall of cell (r, c) that leads to an unvisited in-bounds cell."""
    rows, cols = cell_info.shape[:2]
    for idx, (dr, dc) in enumerate(DIRECTIONS):
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and not cell_info[nr, nc, CHANNEL_VISITED]:
            memory.append((r, c, idx))


def wall_status_to_matrix(cell_info: np.ndarray) -> np.ndarray:
    """Convert the per-cell wall-status structure into a 0/1 maze matrix."""
    rows, cols = cell_info.shape[:2]
    maze = np.ones((2 * rows + 1, 2 * cols + 1), dtype=np.uint8)
    maze[1::2, 1::2] = 0  # cell positions are always paths
    open_north = cell_info[:, :, 1] == 0
    open_south = cell_info[:, :, 2] == 0
    open_west = cell_info[:, :, 3] == 0
    open_east = cell_info[:, :, 4] == 0
    maze[0:2 * rows:2, 1::2][open_north] = 0
    maze[2:2 * rows + 1:2, 1::2][open_south] = 0
    maze[1::2, 0:2 * cols:2][open_west] = 0
    maze[1::2, 2:2 * cols + 1:2][open_east] = 0
    return maze


def generate_maze(rows: int, cols: int, start_cell: Tuple[int, int] = (0, 0),
                  seed: Optional[int] = None) -> Tuple[np.ndarray, np.ndarray]:
    """Generate a perfect maze with randomized Prim's algorithm.

    Returns:
        (maze_matrix, cell_info):
          maze_matrix - uint8 matrix of shape (2*rows+1, 2*cols+1), 1 = wall, 0 = path.
          cell_info   - uint8 array of shape (rows, cols, 5) holding the visit flag and
                        the four wall statuses (1 = wall present) for every cell.
    """
    if rows < 1 or cols < 1:
        raise ValueError(f"maze dimensions must be positive, got rows={rows}, cols={cols}")
    sr, sc = start_cell
    if not (0 <= sr < rows and 0 <= sc < cols):
        raise ValueError(f"start cell {[sr, sc]} is outside the maze of {rows}x{cols} cells")

    rng = random.Random(seed)
    cell_info = np.zeros((rows, cols, 5), dtype=np.uint8)
    cell_info[:, :, 1:] = 1  # all walls present initially

    # memory: frontier walls as (cell_row, cell_col, direction_index).
    memory: List[Tuple[int, int, int]] = []
    cell_info[sr, sc, CHANNEL_VISITED] = 1
    _add_frontier(cell_info, memory, sr, sc)

    while memory:
        # Randomly select a frontier wall (swap-remove keeps this O(1)).
        k = rng.randrange(len(memory))
        memory[k], memory[-1] = memory[-1], memory[k]
        r, c, idx = memory.pop()
        dr, dc = DIRECTIONS[idx]
        nr, nc = r + dr, c + dc
        if cell_info[nr, nc, CHANNEL_VISITED]:
            continue
        cell_info[r, c, 1 + idx] = 0
        cell_info[nr, nc, 1 + OPPOSITE[idx]] = 0
        cell_info[nr, nc, CHANNEL_VISITED] = 1
        _add_frontier(cell_info, memory, nr, nc)

    return wall_status_to_matrix(cell_info), cell_info
