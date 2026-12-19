"""Depth-first search pathfinding."""

import time

from .common import make_result, neighbors_of, prepare_search, reconstruct_path


def dfs_solve(maze_matrix, start_point, end_point):
    """Find a path with an explicit stack.

    Returns a dict with found_solution, path (start -> end), explored_nodes_count,
    path_length, search_time and visit_order (nodes in visiting order).
    """
    grid, start, end = prepare_search(maze_matrix, start_point, end_point)

    t0 = time.perf_counter()
    stack = [start]
    parent = {start: None}  # also serves as the visited set
    visit_order = []
    found = False
    while stack:
        node = stack.pop()
        visit_order.append(node)
        if node == end:
            found = True
            break
        for nb in neighbors_of(grid, node[0], node[1]):
            if nb not in parent:
                parent[nb] = node
                stack.append(nb)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, end) if found else []
    return make_result("dfs", found, path, len(visit_order), elapsed, visit_order)
