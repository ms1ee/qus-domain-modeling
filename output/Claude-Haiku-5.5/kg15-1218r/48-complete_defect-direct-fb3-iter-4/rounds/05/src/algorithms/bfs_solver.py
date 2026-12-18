"""Breadth-first search pathfinder (guarantees the shortest path).

Explored nodes = nodes expanded (dequeued) before the end is reached.
"""

import time
from collections import deque

from maze_validator import get_open_neighbors

from .search_common import make_result, prepare_search, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with BFS.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time and error.
    """
    began = time.perf_counter()
    grid, start, end, error = prepare_search(maze_matrix, start_point, end_point)
    if error is not None:
        return make_result(False, [], 0, 0.0, error)

    queue = deque([start])
    parents = {start: None}
    explored = 0
    found = False
    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for neighbor in get_open_neighbors(grid, node):
            if neighbor not in parents:
                parents[neighbor] = node
                queue.append(neighbor)

    path = reconstruct_path(parents, end) if found else []
    elapsed = time.perf_counter() - began
    return make_result(found, path, explored, elapsed)
