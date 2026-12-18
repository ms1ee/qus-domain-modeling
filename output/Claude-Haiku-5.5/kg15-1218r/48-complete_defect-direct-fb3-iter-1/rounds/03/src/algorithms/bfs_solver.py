"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from grid_utils import build_result, iter_open_neighbors, reconstruct_path


def solve_bfs(maze, start, end):
    """Find the shortest path with queue-based breadth-first search.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length, search_time.
    """
    began = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    parent = {}
    queue = deque([start])
    visited[start] = True
    explored = 0
    found = False

    while queue:
        current = queue.popleft()
        explored += 1
        if current == end:
            found = True
            break
        for nb in iter_open_neighbors(maze, current):
            if not visited[nb]:
                visited[nb] = True
                parent[nb] = current
                queue.append(nb)

    path = reconstruct_path(parent, start, end) if found else []
    return build_result(found, path, explored, time.perf_counter() - began)
