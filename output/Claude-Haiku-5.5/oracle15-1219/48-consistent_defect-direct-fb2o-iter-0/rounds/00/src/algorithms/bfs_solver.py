"""Breadth-first search pathfinding (guarantees the shortest path)."""

import time
from collections import deque

from .common import make_result, neighbors_of, prepare_search, reconstruct_path


def bfs_solve(maze_matrix, start_point, end_point):
    """Find the shortest path with a FIFO queue.

    Returns a dict with found_solution, path (start -> end), explored_nodes_count,
    path_length, search_time and visit_order.
    """
    grid, start, end = prepare_search(maze_matrix, start_point, end_point)

    t0 = time.perf_counter()
    queue = deque([start])
    parent = {start: None}
    visit_order = []
    found = False
    while queue:
        node = queue.popleft()
        visit_order.append(node)
        if node == end:
            found = True
            break
        for nb in neighbors_of(grid, node[0], node[1]):
            if nb not in parent:
                parent[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, end) if found else []
    return make_result("bfs", found, path, len(visit_order), elapsed, visit_order)
