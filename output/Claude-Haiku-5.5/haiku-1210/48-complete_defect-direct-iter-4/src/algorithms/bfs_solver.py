"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms.common import make_result, open_neighbors, prepare_search, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find a shortest path with a FIFO queue breadth-first search.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length, search_time and error.
    """
    try:
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return make_result(error=str(exc))

    began = time.perf_counter()
    parent = {start: None}
    queue = deque([start])
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for neighbour in open_neighbors(grid, node):
            if neighbour not in parent:
                parent[neighbour] = node
                queue.append(neighbour)

    elapsed = time.perf_counter() - began
    if not found:
        return make_result(False, [], explored, elapsed)
    return make_result(True, reconstruct_path(parent, end), explored, elapsed)
