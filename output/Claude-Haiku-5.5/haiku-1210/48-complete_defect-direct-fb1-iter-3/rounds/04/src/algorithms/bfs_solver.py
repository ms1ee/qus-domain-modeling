"""Breadth-first search pathfinding (shortest path on unweighted grid)."""

import time
from collections import deque

from algorithms.common import build_result, open_neighbors, reconstruct_path


def solve_bfs(maze, start, end):
    """Find the shortest path using a FIFO queue.

    Returns:
        dict with found_solution, path (list of (row, col) tuples),
        explored_nodes_count, path_length and search_time.
    """
    begin = time.perf_counter()
    queue = deque([start])
    visited = {start}
    parent = {}
    explored = 0
    found = False

    while queue:
        current = queue.popleft()
        explored += 1
        if current == end:
            found = True
            break
        for neighbor in open_neighbors(maze, current):
            if neighbor not in visited:
                visited.add(neighbor)
                parent[neighbor] = current
                queue.append(neighbor)

    path = reconstruct_path(parent, start, end) if found else []
    return build_result(found, path, explored, time.perf_counter() - begin)
