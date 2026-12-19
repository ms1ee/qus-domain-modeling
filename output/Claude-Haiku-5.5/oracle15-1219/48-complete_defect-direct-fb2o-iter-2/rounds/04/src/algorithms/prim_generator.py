"""Prim's algorithm maze generation.

Keeps a frontier of candidate walls between visited and unvisited cells and
randomly opens them, which yields a perfect (fully connected, acyclic) maze.
"""

import numpy as np

from config import DIRECTIONS, PATH, WALL


def _add_frontier(r, c, height, width, visited, frontier):
    """Append walls around cell (r, c) that lead to unvisited cells."""
    for dr, dc in DIRECTIONS:
        wr, wc = r + dr, c + dc
        nr, nc = r + 2 * dr, c + 2 * dc
        if 1 <= nr < height - 1 and 1 <= nc < width - 1 and not visited[nr, nc]:
            frontier.append((wr, wc, nr, nc))


def generate_prim_maze(height, width, start, rng):
    """Generate a perfect maze with Prim's algorithm.

    Args:
        height, width: odd integers >= 3.
        start: (row, col) odd-indexed cell to start from.
        rng: object with randrange(n) (e.g. random.Random).

    Returns:
        (maze_map, maze_state):
            maze_map: uint8 matrix, 1 = wall, 0 = open.
            maze_state: uint8 matrix, 1 where a cell was visited.
    """
    if height < 3 or width < 3 or height % 2 == 0 or width % 2 == 0:
        raise ValueError("Prim generator requires odd dimensions of at least 3")

    maze_map = np.full((height, width), WALL, dtype=np.uint8)
    maze_state = np.zeros((height, width), dtype=np.uint8)

    sr, sc = start
    maze_map[sr, sc] = PATH
    maze_state[sr, sc] = 1
    frontier = []
    memory = []  # opened walls

    _add_frontier(sr, sc, height, width, maze_state, frontier)
    while frontier:
        idx = rng.randrange(len(frontier))
        frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
        wr, wc, nr, nc = frontier.pop()
        if maze_state[nr, nc]:
            continue
        maze_map[wr, wc] = PATH
        maze_map[nr, nc] = PATH
        maze_state[nr, nc] = 1
        memory.append((wr, wc))
        _add_frontier(nr, nc, height, width, maze_state, frontier)

    return maze_map, maze_state
