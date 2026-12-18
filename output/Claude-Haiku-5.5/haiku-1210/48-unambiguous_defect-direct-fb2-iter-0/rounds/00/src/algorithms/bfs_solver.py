"""Breadth-first search path finding (guarantees the shortest path)."""

import time
from collections import deque

import numpy as np

from algorithms.common import build_result, check_endpoints, neighbors, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with BFS.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length and search_time.

    Raises ValueError for invalid endpoints.
    """
    maze = np.asarray(maze_matrix)
    start, end = check_endpoints(maze, start_point, end_point)

    t0 = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    parent = {}
    queue = deque([start])
    visited[start] = True
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for nb in neighbors(maze, node[0], node[1]):
            if not visited[nb]:
                visited[nb] = True
                parent[nb] = node
                queue.append(nb)

    path = reconstruct_path(parent, start, end) if found else []
    return build_result(found, path, explored, time.perf_counter() - t0)
