"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.common import make_result, open_neighbors, prepare_inputs, reconstruct_path
from config import PATH


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with queue-based breadth-first search.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length and search_time. Raises ValueError for invalid inputs.
    """
    maze, start, end = prepare_inputs(maze_matrix, start_point, end_point)
    open_mask = maze == PATH
    rows, cols = maze.shape

    t0 = time.perf_counter()
    visited = np.zeros((rows, cols), dtype=bool)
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
        for nb in open_neighbors(open_mask, node):
            if not visited[nb]:
                visited[nb] = True
                parent[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, start, end) if found else []
    return make_result(found, path, explored, elapsed)
