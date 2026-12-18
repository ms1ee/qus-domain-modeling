"""Breadth-first search pathfinding; guarantees a shortest path on unit-cost grids."""

import time
from collections import deque

from algorithms.grid_utils import open_neighbors, reconstruct_path


def solve_bfs(maze, start, end):
    """Find a shortest path from start to end with breadth-first search.

    Returns:
        dict with found_solution, path (start -> end), explored_nodes_count,
        search_time and visit_order.
    """
    begin = time.perf_counter()
    queue = deque([start])
    parent = {start: None}
    discovered = {start}
    visit_order = []
    found = False

    while queue:
        node = queue.popleft()
        visit_order.append(node)
        if node == end:
            found = True
            break
        for nb in open_neighbors(maze, node):
            if nb not in discovered:
                discovered.add(nb)
                parent[nb] = node
                queue.append(nb)

    path = reconstruct_path(parent, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": len(visit_order),
        "search_time": time.perf_counter() - begin,
        "visit_order": visit_order,
    }
