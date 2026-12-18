"""Recursive-backtracker (DFS) maze generation.

Builds two matrices for the maze:
  maze_map   - the maze shape (uint8, 0 = path, 1 = wall)
  maze_state - visit status of each cell
and uses a stack plus a memory list that records every DFS step.
"""

import numpy as np

from algorithms.common import DIRECTIONS


def generate(rows, cols, start_cell, rng):
    """Generate a perfect maze with iterative DFS.

    Parameters:
        rows, cols: number of cells per dimension.
        start_cell: (row, col) cell index where carving starts.
        rng: random.Random instance used for neighbour selection.

    Returns:
        dict with keys maze_matrix, maze_state, memory.
    """
    maze_map = np.ones((2 * rows - 1, 2 * cols - 1), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)
    memory = []

    sr, sc = int(start_cell[0]), int(start_cell[1])
    maze_state[sr, sc] = 1
    maze_map[2 * sr, 2 * sc] = 0
    stack = [(sr, sc)]
    memory.append(("push", (sr, sc)))

    while stack:
        r, c = stack[-1]
        unvisited = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze_state[nr, nc] == 0:
                unvisited.append((dr, dc))
        if not unvisited:
            stack.pop()
            memory.append(("backtrack", (r, c)))
            continue
        dr, dc = rng.choice(unvisited)
        nr, nc = r + dr, c + dc
        maze_map[2 * r + dr, 2 * c + dc] = 0  # open the wall between cells
        maze_map[2 * nr, 2 * nc] = 0
        maze_state[nr, nc] = 1
        stack.append((nr, nc))
        memory.append(("carve", (r, c), (nr, nc)))

    return {"maze_matrix": maze_map, "maze_state": maze_state, "memory": memory}
