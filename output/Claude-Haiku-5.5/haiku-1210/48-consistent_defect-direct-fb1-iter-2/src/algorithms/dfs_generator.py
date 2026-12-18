"""Depth-first (recursive backtracker) maze generation."""

import random
from typing import Optional, Tuple

import numpy as np

from algorithms.common import DIRECTIONS, PATH_VALUE, WALL_VALUE, cell_positions

Coord = Tuple[int, int]


def generate_dfs_maze(
    rows: int,
    cols: int,
    start_point: Coord = (0, 0),
    rng: Optional[random.Random] = None,
) -> Tuple[np.ndarray, Coord, Coord]:
    """Generate an acyclic, connected maze using iterative DFS.

    Args:
        rows: Number of matrix rows.
        cols: Number of matrix columns.
        start_point: Starting cell (row, col); the lattice is aligned so that
            this point is always a cell.
        rng: Optional random generator for reproducibility.

    Returns:
        (maze_matrix uint8 with 0 = path and 1 = wall, start, end)
    """
    rng = rng or random.Random()
    sr, sc = int(start_point[0]), int(start_point[1])
    if not (0 <= sr < rows and 0 <= sc < cols):
        raise ValueError(f"start_point {[sr, sc]} is out of bounds for ({rows}, {cols})")

    row_cells = cell_positions(rows, sr % 2)
    col_cells = cell_positions(cols, sc % 2)
    ch, cw = len(row_cells), len(col_cells)

    # maze_map: the maze shape; maze_state: visit status of each matrix cell.
    maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)
    visited = [[False] * cw for _ in range(ch)]

    si, sj = sr // 2, sc // 2
    visited[si][sj] = True
    maze_map[row_cells[si], col_cells[sj]] = PATH_VALUE
    maze_state[row_cells[si], col_cells[sj]] = 1

    memory = [(si, sj)]  # DFS stack of visited cell indices
    while memory:
        ci, cj = memory[-1]
        options = [
            (ci + dr, cj + dc)
            for dr, dc in DIRECTIONS
            if 0 <= ci + dr < ch and 0 <= cj + dc < cw and not visited[ci + dr][cj + dc]
        ]
        if not options:
            memory.pop()
            continue
        ni, nj = rng.choice(options)
        # Open the wall between the two cells.
        wr = (row_cells[ci] + row_cells[ni]) // 2
        wc = (col_cells[cj] + col_cells[nj]) // 2
        maze_map[wr, wc] = PATH_VALUE
        visited[ni][nj] = True
        maze_map[row_cells[ni], col_cells[nj]] = PATH_VALUE
        maze_state[row_cells[ni], col_cells[nj]] = 1
        memory.append((ni, nj))

    end = (row_cells[-1], col_cells[-1])
    return maze_map, (sr, sc), end
