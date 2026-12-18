"""Depth-first search pathfinding."""

import time

import numpy as np

from algorithms._common import failure_result, make_result, prepare_search, reconstruct_path
from utils.coords import neighbors

ALGORITHM_NAME = "dfs"


def solve_dfs(maze_matrix, start_point, end_point) -> dict:
    """Find a path with stack-based depth-first search.

    The parent map records the DFS tree so the discovered path can be
    rebuilt by backtracking from the end point.

    Returns:
        dict with found_solution, path ([row, col] list), path_length,
        explored_nodes_count, search_time, algorithm and error.
    """
    try:
        passable, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return failure_result(ALGORITHM_NAME, str(exc))

    t0 = time.perf_counter()
    visited = np.zeros(passable.shape, dtype=bool)
    parent = {start: None}
    visited[start] = True
    stack = [start]
    explored = 0
    found = False

    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for nb in neighbors(node, passable.shape):
            if passable[nb] and not visited[nb]:
                visited[nb] = True
                parent[nb] = node
                stack.append(nb)

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, end) if found else []
    return make_result(ALGORITHM_NAME, found, path, explored, elapsed)
