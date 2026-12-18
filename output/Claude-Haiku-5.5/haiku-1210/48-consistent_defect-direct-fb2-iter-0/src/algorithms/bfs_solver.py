"""Breadth-first search pathfinding; guarantees the shortest path."""

import time
from collections import deque

from utils.grid import make_result, neighbors, reconstruct_path


def solve(maze_matrix, start, end):
    """Search for the shortest path from start to end with BFS."""
    begin = time.perf_counter()
    parent = {start: None}
    queue = deque([start])
    visit_order = []
    found = False

    while queue:
        node = queue.popleft()
        visit_order.append(node)
        if node == end:
            found = True
            break
        for nb in neighbors(maze_matrix, node):
            if nb not in parent:
                parent[nb] = node
                queue.append(nb)

    elapsed = time.perf_counter() - begin
    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, visit_order, len(visit_order), elapsed)
