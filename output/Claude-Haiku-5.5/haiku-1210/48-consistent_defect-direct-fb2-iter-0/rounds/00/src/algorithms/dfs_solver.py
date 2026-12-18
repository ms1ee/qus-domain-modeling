"""Depth-first search pathfinding using an explicit stack."""

import time

from utils.grid import make_result, neighbors, reconstruct_path


def solve(maze_matrix, start, end):
    """Search for a path from start to end with DFS.

    Returns a dict with found_solution, path (start->end), visit_order,
    explored_nodes_count, path_length and search_time.
    """
    begin = time.perf_counter()
    parent = {start: None}
    stack = [start]
    visit_order = []
    found = False

    while stack:
        node = stack.pop()
        visit_order.append(node)
        if node == end:
            found = True
            break
        for nb in neighbors(maze_matrix, node):
            if nb not in parent:
                parent[nb] = node
                stack.append(nb)

    elapsed = time.perf_counter() - begin
    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, visit_order, len(visit_order), elapsed)
