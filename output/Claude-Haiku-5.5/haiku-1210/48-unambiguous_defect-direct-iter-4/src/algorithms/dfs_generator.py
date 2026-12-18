"""Depth-first (recursive backtracker) maze generation."""

import random
from typing import Optional, Tuple

import numpy as np

DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_maze(rows: int, cols: int, start_cell: Tuple[int, int] = (0, 0),
                  seed: Optional[int] = None) -> Tuple[np.ndarray, np.ndarray]:
    """Generate a perfect maze with iterative DFS.

    Args:
        rows: number of cell rows.
        cols: number of cell columns.
        start_cell: starting cell as (cell_row, cell_col).
        seed: optional random seed for reproducibility.

    Returns:
        (maze_map, maze_state):
          maze_map   - uint8 matrix of shape (2*rows+1, 2*cols+1), 1 = wall, 0 = path.
          maze_state - uint8 matrix of shape (rows, cols), 1 = visited cell.
    """
    if rows < 1 or cols < 1:
        raise ValueError(f"maze dimensions must be positive, got rows={rows}, cols={cols}")
    sr, sc = start_cell
    if not (0 <= sr < rows and 0 <= sc < cols):
        raise ValueError(f"start cell {[sr, sc]} is outside the maze of {rows}x{cols} cells")

    rng = random.Random(seed)
    maze_map = np.ones((2 * rows + 1, 2 * cols + 1), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    # memory: DFS stack of cells currently being expanded.
    memory = [(sr, sc)]
    maze_state[sr, sc] = 1
    maze_map[2 * sr + 1, 2 * sc + 1] = 0

    while memory:
        r, c = memory[-1]
        options = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze_state[nr, nc] == 0:
                options.append((dr, dc, nr, nc))
        if not options:
            memory.pop()
            continue
        dr, dc, nr, nc = rng.choice(options)
        # Carve the wall between the current cell and the chosen neighbour.
        maze_map[2 * r + 1 + dr, 2 * c + 1 + dc] = 0
        maze_map[2 * nr + 1, 2 * nc + 1] = 0
        maze_state[nr, nc] = 1
        memory.append((nr, nc))

    return maze_map, maze_state
