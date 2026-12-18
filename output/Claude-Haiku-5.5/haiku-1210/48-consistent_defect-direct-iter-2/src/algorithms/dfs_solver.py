"""Depth-first search pathfinding using an explicit stack."""

import time

from algorithms.grid_utils import open_neighbors, reconstruct_path


def solve_dfs(maze, start, end):
    """Find a path from start to end with depth-first search.

    Args:
        maze: uint8 maze array (0 = path, 1 = wall).
        start: (row, col) tuple of an open cell.
        end: (row, col) tuple of an open cell.

    Returns:
        dict with found_solution, path (start -> end, empty if not found),
        explored_nodes_count, search_time and visit_order.
    """
    begin = time.perf_counter()
    stack = [start]
    parent = {start: None}
    visited = set()
    visit_order = []
    found = False

    while stack:
        node = stack.pop()
        if node in visited:
            continue
        visited.add(node)
        visit_order.append(node)
        if node == end:
            found = True
            break
        for nb in open_neighbors(maze, node):
            if nb not in visited:
                parent[nb] = node
                stack.append(nb)

    path = reconstruct_path(parent, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": len(visited),
        "search_time": time.perf_counter() - begin,
        "visit_order": visit_order,
    }
