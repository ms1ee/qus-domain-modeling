"""Breadth-first search path finding (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms.common import (
    iter_open_neighbors,
    prepare_search,
    reconstruct_path,
    to_coordinate_list,
)


def bfs_solve(maze_matrix, start_point, end_point):
    """Find a shortest path from start to end using a FIFO queue.

    Returns a dict with: found_solution, path (start to end, [] if none),
    explored_nodes_count, path_length (number of cells), search_time (seconds),
    and visited_order.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    parent = {start: None}
    queue = deque([start])
    order = []
    found = False

    while queue:
        node = queue.popleft()
        order.append(node)
        if node == end:
            found = True
            break
        for neighbor in iter_open_neighbors(maze, node[0], node[1]):
            if neighbor not in parent:
                parent[neighbor] = node
                queue.append(neighbor)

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
