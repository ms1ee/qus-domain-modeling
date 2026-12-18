"""Prim-style maze generation.

Cells sit at odd row/column indices; walls between them sit at even indices.
Each cell has a state vector of length 5: ``[visited, up, down, left, right]``
where the four wall flags are 1 when the wall is present and 0 when opened.
Frontier walls are kept in ``memory``; a random frontier wall is opened whenever
it leads to an unvisited cell, which guarantees a connected acyclic maze.
"""

import numpy as np

# name -> (row offset, column offset, index in the cell state vector)
WALL_DIRECTIONS = {
    "up": (-1, 0, 1),
    "down": (1, 0, 2),
    "left": (0, -1, 3),
    "right": (0, 1, 4),
}
OPPOSITE = {"up": "down", "down": "up", "left": "right", "right": "left"}


def generate_prim_maze(size, start_point, rng):
    """Generate a Prim maze.

    Args:
        size: (rows, cols) of the output matrix.
        start_point: [row, col] of the starting cell (odd indices).
        rng: random.Random-like object providing ``randrange``.

    Returns:
        numpy.ndarray: int32 matrix with 1 for walls and 0 for paths.
    """
    rows, cols = size
    c_rows, c_cols = rows // 2, cols // 2
    if c_rows < 1 or c_cols < 1:
        raise ValueError("maze size is too small for the Prim generator")

    cell_state = np.zeros((c_rows, c_cols, 5), dtype=np.uint8)
    cell_state[:, :, 1:] = 1  # all walls present initially

    s_i = (start_point[0] - 1) // 2
    s_j = (start_point[1] - 1) // 2
    cell_state[s_i, s_j, 0] = 1
    memory = []  # frontier: walls of visited cells leading to possibly unvisited cells

    def add_frontier(i, j):
        for name, (d_r, d_c, _) in WALL_DIRECTIONS.items():
            n_i, n_j = i + d_r, j + d_c
            if 0 <= n_i < c_rows and 0 <= n_j < c_cols and not cell_state[n_i, n_j, 0]:
                memory.append((i, j, name))

    add_frontier(s_i, s_j)
    while memory:
        k = rng.randrange(len(memory))
        memory[k], memory[-1] = memory[-1], memory[k]
        i, j, name = memory.pop()
        d_r, d_c, idx = WALL_DIRECTIONS[name]
        n_i, n_j = i + d_r, j + d_c
        if cell_state[n_i, n_j, 0]:
            continue
        cell_state[i, j, idx] = 0
        cell_state[n_i, n_j, WALL_DIRECTIONS[OPPOSITE[name]][2]] = 0
        cell_state[n_i, n_j, 0] = 1
        add_frontier(n_i, n_j)

    # Convert the wall-status structure into the standard maze matrix.
    maze = np.ones((rows, cols), dtype=np.int32)
    for i in range(c_rows):
        for j in range(c_cols):
            r = 2 * i + 1
            c = 2 * j + 1
            maze[r, c] = 0
            for d_r, d_c, idx in WALL_DIRECTIONS.values():
                if cell_state[i, j, idx] == 0:
                    maze[r + d_r, c + d_c] = 0
    return maze
