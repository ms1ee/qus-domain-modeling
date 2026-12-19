"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.common import as_point, build_result, open_neighbors, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with BFS. Returns the standard solver result dict."""
    maze = np.asarray(maze_matrix, dtype=np.uint8)
    start = as_point(start_point)
    end = as_point(end_point)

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
        for neighbour in open_neighbors(maze, node[0], node[1]):
            if not visited[neighbour]:
                visited[neighbour] = True
                parent[neighbour] = node
                queue.append(neighbour)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, start, end) if found else []
    return build_result(path, explored, elapsed)
