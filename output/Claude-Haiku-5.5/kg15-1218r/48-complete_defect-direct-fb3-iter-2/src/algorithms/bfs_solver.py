"""Breadth-first search path finding; guarantees the shortest path."""

import time
from collections import deque

from algorithms.common import (
    make_search_result,
    passable_neighbors,
    prepare_search,
    reconstruct_path,
)


def solve(maze_matrix, start_point, end_point):
    """Find the shortest path from start_point to end_point using BFS.

    Returns:
        dict with found_solution, path (list of [row, col]), explored_nodes_count,
        path_length (number of cells on the path), search_time and error.
    """
    t0 = time.perf_counter()
    try:
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return make_search_result(False, [], 0, t0, error=str(exc))

    parents = {start: None}
    queue = deque([start])
    explored = 0
    found = False
    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for neighbour in passable_neighbors(grid, node):
            if neighbour not in parents:
                parents[neighbour] = node
                queue.append(neighbour)

    path = reconstruct_path(parents, end) if found else []
    return make_search_result(found, path, explored, t0)
