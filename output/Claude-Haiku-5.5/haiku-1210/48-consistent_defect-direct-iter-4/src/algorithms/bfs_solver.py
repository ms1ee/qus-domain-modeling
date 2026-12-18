"""Breadth-first search pathfinding returning shortest paths."""

import time
from collections import deque

from algorithms.grid import (
    blocked_endpoint_error,
    iter_neighbors,
    make_search_result,
    prepare_search,
    reconstruct_path,
)
from config import PATH_VALUE


def solve(maze_matrix, start_point, end_point):
    """Find a shortest path with BFS.

    Returns:
        dict with found_solution, path (start to end), explored_nodes_count
        (nodes expanded from the queue), path_length, search_time and error.
    """
    grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()
    error = blocked_endpoint_error(grid, start, end)
    if error:
        return make_search_result(False, [], 0, 0.0, error)

    start_t = (start[0], start[1])
    end_t = (end[0], end[1])
    parent = {start_t: None}
    queue = deque([start_t])
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end_t:
            found = True
            break
        for n_row, n_col in iter_neighbors(node[0], node[1], grid.shape):
            nxt = (n_row, n_col)
            if grid[n_row, n_col] == PATH_VALUE and nxt not in parent:
                parent[nxt] = node
                queue.append(nxt)

    elapsed = time.perf_counter() - t0
    if not found:
        return make_search_result(False, [], explored, elapsed)
    return make_search_result(True, reconstruct_path(parent, end_t), explored, elapsed)
