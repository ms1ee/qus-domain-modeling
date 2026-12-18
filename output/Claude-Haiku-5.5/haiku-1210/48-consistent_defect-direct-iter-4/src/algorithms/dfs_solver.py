"""Depth-first search pathfinding with explicit stack and backtracking."""

import time

import numpy as np

from algorithms.grid import (
    blocked_endpoint_error,
    iter_neighbors,
    make_search_result,
    prepare_search,
)
from config import PATH_VALUE


def solve(maze_matrix, start_point, end_point):
    """Find a path with DFS.

    The returned path is the full walk performed by the search, including
    backtracking steps, so consecutive coordinates are always adjacent.
    It starts at start_point and ends at end_point.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time and error.
    """
    grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()
    error = blocked_endpoint_error(grid, start, end)
    if error:
        return make_search_result(False, [], 0, 0.0, error)

    start_t = (start[0], start[1])
    end_t = (end[0], end[1])
    visited = np.zeros(grid.shape, dtype=bool)
    visited[start_t] = True
    explored = 1
    walk = [start_t]
    found = start_t == end_t

    # Stack entries: (node, iterator over its neighbours).
    stack = [(start_t, iter_neighbors(start_t[0], start_t[1], grid.shape))]
    while stack and not found:
        node, neighbor_iter = stack[-1]
        advanced = False
        for n_row, n_col in neighbor_iter:
            if grid[n_row, n_col] == PATH_VALUE and not visited[n_row, n_col]:
                visited[n_row, n_col] = True
                explored += 1
                walk.append((n_row, n_col))
                if (n_row, n_col) == end_t:
                    found = True
                else:
                    stack.append(
                        ((n_row, n_col), iter_neighbors(n_row, n_col, grid.shape))
                    )
                    advanced = True
                break
        if found:
            break
        if not advanced:
            # Dead end: backtrack to the parent node.
            stack.pop()
            if stack:
                walk.append(stack[-1][0])

    elapsed = time.perf_counter() - t0
    if not found:
        return make_search_result(False, [], explored, elapsed)
    path = [[r, c] for r, c in walk]
    return make_search_result(True, path, explored, elapsed)
