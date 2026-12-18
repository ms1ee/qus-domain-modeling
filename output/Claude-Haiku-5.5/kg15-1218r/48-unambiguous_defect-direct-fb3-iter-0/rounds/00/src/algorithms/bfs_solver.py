"""Breadth-first search pathfinder guaranteeing the shortest path."""

import time
from collections import deque

from algorithms.common import (error_result, make_result, open_neighbors,
                               prepare_search, reconstruct_path)


def solve(maze_matrix, start_point, end_point):
    """Find the shortest path from start to end with BFS.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time and message.
    """
    ok, msg, grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    if not ok:
        return error_result(msg)

    began = time.perf_counter()
    parent = {start: None}
    visited = {start}
    queue = deque([start])
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(grid, node):
            if nb not in visited:
                visited.add(nb)
                parent[nb] = node
                queue.append(nb)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, start, end) if found else []
    message = "Shortest path found" if found else "No path exists between start and end"
    return make_result(path, explored, elapsed, message)
