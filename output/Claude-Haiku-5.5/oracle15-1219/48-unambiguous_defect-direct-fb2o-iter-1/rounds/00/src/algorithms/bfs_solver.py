"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms.common import build_open_grid, build_result, iter_open_neighbors, reconstruct_path


def solve(maze_matrix, start_point, end_point):
    """Find the shortest path with queue-based breadth-first search.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length, search_time.
    """
    began = time.perf_counter()
    open_grid = build_open_grid(maze_matrix)
    rows = len(open_grid)
    cols = len(open_grid[0])
    start = (int(start_point[0]), int(start_point[1]))
    end = (int(end_point[0]), int(end_point[1]))

    visited = [[False] * cols for _ in range(rows)]
    parents = {}
    queue = deque([start])
    visited[start[0]][start[1]] = True
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for nb in iter_open_neighbors(open_grid, node):
            if not visited[nb[0]][nb[1]]:
                visited[nb[0]][nb[1]] = True
                parents[nb] = node
                queue.append(nb)

    path = reconstruct_path(parents, start, end) if found else []
    return build_result(found, path, explored, time.perf_counter() - began)
