"""PRIM-based maze generation."""

import numpy as np

OPEN_VALUE = 0
WALL_VALUE = 1
DIRECTIONS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate_prim_maze(rows, cols, start, rng):
    """Generate a maze with randomized Prim's algorithm.

    Args:
        rows, cols: matrix dimensions.
        start: (row, col) cell coordinate with even indices.
        rng: numpy random Generator.

    Returns:
        numpy.ndarray of dtype uint8 with values 0 (open) and 1 (wall).
    """
    maze = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    visited = np.zeros((rows, cols), dtype=bool)  # visit flags
    memory = []  # candidate walls: (wall_r, wall_c, target_r, target_c)

    def open_cell(cell):
        visited[cell] = True
        maze[cell] = OPEN_VALUE
        r, c = cell
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[nr, nc]:
                memory.append((r + dr // 2, c + dc // 2, nr, nc))

    open_cell(start)
    while memory:
        index = int(rng.integers(len(memory)))
        memory[index], memory[-1] = memory[-1], memory[index]
        wr, wc, tr, tc = memory.pop()
        if visited[tr, tc]:
            continue
        maze[wr, wc] = OPEN_VALUE  # open the wall
        open_cell((tr, tc))
    return maze
