"""Recursive-backtracker (DFS) maze generation."""

import numpy as np

from config import WALL, PATH


def generate_dfs_maze(rows, cols, start_point, rng=None):
    """Generate a perfect maze with iterative DFS carving.

    Args:
        rows, cols: odd matrix dimensions.
        start_point: (row, col) starting position; snapped to nearest cell.
        rng: numpy random Generator (optional).

    Returns:
        (maze_map, start_coordinate) where maze_map is uint8 with 0=path, 1=wall
        and start_coordinate is [row, col] of the actual start cell.
    """
    if rng is None:
        rng = np.random.default_rng()
    cell_rows = (rows + 1) // 2
    cell_cols = (cols + 1) // 2

    maze_map = np.full((rows, cols), WALL, dtype=np.uint8)
    maze_state = np.zeros((cell_rows, cell_cols), dtype=bool)  # visit status

    si = min(max(start_point[0] // 2, 0), cell_rows - 1)
    sj = min(max(start_point[1] // 2, 0), cell_cols - 1)

    maze_state[si, sj] = True
    maze_map[2 * si, 2 * sj] = PATH
    memory = [(si, sj)]  # DFS stack of visited cells

    directions = ((-1, 0), (1, 0), (0, -1), (0, 1))
    while memory:
        ci, cj = memory[-1]
        unvisited = []
        for di, dj in directions:
            ni, nj = ci + di, cj + dj
            if 0 <= ni < cell_rows and 0 <= nj < cell_cols and not maze_state[ni, nj]:
                unvisited.append((ni, nj))
        if not unvisited:
            memory.pop()
            continue
        ni, nj = unvisited[int(rng.integers(len(unvisited)))]
        maze_state[ni, nj] = True
        maze_map[2 * ni, 2 * nj] = PATH
        # carve the passage between the two cells
        maze_map[ci + ni, cj + nj] = PATH
        memory.append((ni, nj))

    return maze_map, [2 * si, 2 * sj]
