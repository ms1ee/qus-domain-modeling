"""Breadth-first search pathfinding (guarantees the shortest path)."""

import time
from collections import deque

import numpy as np

from algorithms.common import iter_open_neighbors, make_result, prepare_search, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path from start to end using breadth-first search.

    Returns:
        dict with keys found_solution, path, explored_nodes_count,
        path_length, search_time and error.
    """
    try:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return make_result(False, [], 0, 0.0, error=str(exc))

    t0 = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    visited[start] = True
    parent = {start: None}
    queue = deque([start])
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

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, explored, elapsed)
