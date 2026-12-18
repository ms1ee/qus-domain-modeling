"""Depth-first search (recursive backtracker) maze generation."""

import numpy as np

OPEN_VALUE = 0
WALL_VALUE = 1
DIRECTIONS = ((-2, 0), (2, 0), (0, -2), (0, 2))


def generate_dfs_maze(rows, cols, start, rng):
    """Generate a maze with iterative DFS.

    Args:
        rows, cols: matrix dimensions.
        start: (row, col) cell coordinate with even indices.
        rng: numpy random Generator.

    Returns:
        numpy.ndarray of dtype uint8 with values 0 (open) and 1 (wall).
    """
    maze = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=bool)  # visit status
    memory = [start]  # DFS state stack
    maze_state[start] = True
    maze[start] = OPEN_VALUE

    while memory:
        r, c = memory[-1]
        options = []
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not maze_state[nr, nc]:
                options.append((nr, nc))
        if not options:
            memory.pop()  # backtrack
            continue
        nr, nc = options[int(rng.integers(len(options)))]
        maze[(r + nr) // 2, (c + nc) // 2] = OPEN_VALUE  # carve wall between cells
        maze[nr, nc] = OPEN_VALUE
        maze_state[nr, nc] = True
        memory.append((nr, nc))
    return maze
