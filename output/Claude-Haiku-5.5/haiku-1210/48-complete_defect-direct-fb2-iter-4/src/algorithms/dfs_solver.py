"""Depth-first pathfinding using an explicit stack with backtracking."""

import time

from algorithms.common import check_search_inputs, make_result, neighbors4, reconstruct_path
from config import PASSAGE


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with stack-based depth-first search.

    Returns:
        dict with algorithm, found_solution, path ([row, col] list),
        explored_nodes_count, path_length (number of cells), search_time
        (seconds) and error (None on success).

    Raises:
        TypeError / ValueError for invalid maze or coordinates.
    """
    maze, start, end = check_search_inputs(maze_matrix, start_point, end_point)

    import numpy as np  # local import keeps module header minimal

    began = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    parent = {start: None}
    stack = [start]
    explored = 0
    found = False

    while stack:
        current = stack.pop()
        if visited[current]:
            continue  # stale entry: backtrack to the next pending state
        visited[current] = True
        explored += 1
        if current == end:
            found = True
            break
        for nb in neighbors4(current, maze.shape):
            if maze[nb] == PASSAGE and not visited[nb]:
                parent[nb] = current
                stack.append(nb)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return make_result("dfs", found, path, explored, elapsed)
