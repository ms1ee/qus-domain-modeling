"""Depth-first (recursive backtracker) maze generation.

The maze is built on a cell grid: cell (i, j) lives at matrix position
(2*i, 2*j); the position between two adjacent cells is a passage or a wall.
"""

from typing import Dict, List, Tuple

import numpy as np

CELL_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def generate_dfs_maze(cell_rows: int, cell_cols: int, start_cell: Tuple[int, int],
                      rng: np.random.Generator) -> Tuple[np.ndarray, Dict[str, int]]:
    """Generate a maze with DFS.

    Args:
        cell_rows: number of cell rows.
        cell_cols: number of cell columns.
        start_cell: starting cell index (row, col) in cell coordinates.
        rng: numpy random generator.

    Returns:
        (maze_map, stats) where maze_map is a uint8 matrix of shape
        (2*cell_rows-1, 2*cell_cols-1) with values 0 (path) and 1 (wall).
    """
    height = 2 * cell_rows - 1
    width = 2 * cell_cols - 1
    # maze_map: maze shape, initially all walls
    maze_map = np.ones((height, width), dtype=np.uint8)
    # maze_state: visit status of each cell
    maze_state = np.zeros((cell_rows, cell_cols), dtype=np.uint8)

    si, sj = int(start_cell[0]), int(start_cell[1])
    memory: List[Tuple[int, int]] = [(si, sj)]  # DFS stack
    maze_state[si, sj] = 1
    maze_map[2 * si, 2 * sj] = 0
    peak = 1
    carve_steps = 0

    while memory:
        ci, cj = memory[-1]
        candidates = []
        for dr, dc in CELL_DIRECTIONS:
            ni, nj = ci + dr, cj + dc
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and maze_state[ni, nj] == 0:
                candidates.append((ni, nj))
        if not candidates:
            memory.pop()
            continue
        ni, nj = candidates[int(rng.integers(len(candidates)))]
        maze_state[ni, nj] = 1
        maze_map[2 * ni, 2 * nj] = 0
        # passage between (2*ci, 2*cj) and (2*ni, 2*nj)
        maze_map[ci + ni, cj + nj] = 0
        memory.append((ni, nj))
        peak = max(peak, len(memory))
        carve_steps += 1

    return maze_map, {"memory_peak": peak, "carve_steps": carve_steps}
