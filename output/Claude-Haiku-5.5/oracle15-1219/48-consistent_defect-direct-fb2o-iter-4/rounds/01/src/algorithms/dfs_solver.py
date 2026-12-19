"""Depth-first search path finding."""

import time

import numpy as np

from algorithms.common import (
    iter_open_neighbors,
    prepare_search,
    reconstruct_path,
    to_coordinate_list,
)


def dfs_solve(maze_matrix, start_point, end_point):
    """Find a path from start to end with an explicit stack.

    Parent links are kept so that backtracking yields a valid start-to-end path.
    Returns a dict with: found_solution, path (start to end, [] if none),
    explored_nodes_count, path_length (number of cells), search_time (seconds),
    and visited_order (all nodes in visiting order).
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    visited = np.zeros(maze.shape, dtype=bool)
    parent = {start: None}
    stack = [start]
    order = []
    found = False

    while stack:
        node = stack.pop()
        if visited[node]:
            continue
        visited[node] = True
        order.append(node)
        if node == end:
            found = True
            break
        for neighbor in iter_open_neighbors(maze, node[0], node[1]):
            if not visited[neighbor]:
                parent[neighbor] = node
                stack.append(neighbor)

    elapsed = time.perf_counter() - began
    path = to_coordinate_list(reconstruct_path(parent, end)) if found else []

    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": len(order),
        "path_length": len(path),
        "search_time": elapsed,
        "visited_order": to_coordinate_list(order),
    }
