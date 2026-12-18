"""Breadth-first search pathfinding (guarantees the shortest path)."""

import time
from collections import deque

import numpy as np

from algorithms._common import failure_result, make_result, prepare_search, reconstruct_path
from utils.coords import neighbors

ALGORITHM_NAME = "bfs"


def solve_bfs(maze_matrix, start_point, end_point) -> dict:
    """Find the shortest path with queue-based breadth-first search.

    Returns:
        dict with found_solution, path ([row, col] list), path_length,
        explored_nodes_count, search_time, algorithm and error.
    """
    try:
        passable, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return failure_result(ALGORITHM_NAME, str(exc))

    t0 = time.perf_counter()
    visited = np.zeros(passable.shape, dtype=bool)
    parent = {start: None}
    visited[start] = True
    queue = deque([start])
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for nb in neighbors(node, passable.shape):
            if passable[nb] and not visited[nb]:
                visited[nb] = True
                parent[nb] = node
                queue.append(nb)

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, end) if found else []
    return make_result(ALGORITHM_NAME, found, path, explored, elapsed)
