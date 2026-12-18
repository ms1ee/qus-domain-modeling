"""Depth-first (recursive backtracker) maze generation.

The maze is built on a node grid whose nodes sit at even row/column indices.
Odd indices hold the walls/passages between neighbouring nodes. Starting from
the start node, the algorithm repeatedly picks a random unvisited node two
steps away, carves through the wall in between, and backtracks when stuck.
The result is a spanning tree of the node grid: acyclic and fully connected.
"""

import numpy as np


def generate_dfs_maze(size, start_point, rng):
    """Generate a DFS maze.

    Args:
        size: (rows, cols) of the output matrix.
        start_point: [row, col] carving origin (must be an even-index node).
        rng: random.Random-like object providing ``randrange``.

    Returns:
        numpy.ndarray: uint8 matrix with 1 for walls and 0 for paths.
    """
    rows, cols = size
    # maze_map: the maze shape; maze_state: visit status of the nodes.
    maze_map = np.ones((rows, cols), dtype=np.uint8)
    maze_state = np.zeros((rows, cols), dtype=np.uint8)

    s_row, s_col = start_point
    maze_map[s_row, s_col] = 0
    maze_state[s_row, s_col] = 1
    memory = [(s_row, s_col)]  # DFS stack of visited nodes

    while memory:
        row, col = memory[-1]
        candidates = []
        for d_row, d_col in ((-2, 0), (2, 0), (0, -2), (0, 2)):
            n_row = row + d_row
            n_col = col + d_col
            if 0 <= n_row < rows and 0 <= n_col < cols and maze_state[n_row, n_col] == 0:
                candidates.append((n_row, n_col))
        if candidates:
            n_row, n_col = candidates[rng.randrange(len(candidates))]
            # Open the wall between the current node and the chosen node.
            maze_map[(row + n_row) // 2, (col + n_col) // 2] = 0
            maze_map[n_row, n_col] = 0
            maze_state[n_row, n_col] = 1
            memory.append((n_row, n_col))
        else:
            memory.pop()  # backtrack

    return maze_map
