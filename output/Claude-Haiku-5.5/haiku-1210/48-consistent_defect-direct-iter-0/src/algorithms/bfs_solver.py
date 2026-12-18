"""Breadth-first search pathfinding (guaranteed shortest path)."""

import time
from collections import deque

import numpy as np

from algorithms.common import (check_search_inputs, make_search_result,
                               open_neighbors, reconstruct_path)

ALGORITHM = "bfs"


def solve(maze_matrix, start_point, end_point):
    """Find the shortest path using a FIFO queue.

    Returns:
        dict with found_solution, path (start to end), explored_nodes_count,
        path_length, search_time, error.
    """
    began = time.perf_counter()
    error, start, end = check_search_inputs(maze_matrix, start_point, end_point)
    if error is not None:
        return make_search_result(ALGORITHM, False, [], 0,
                                  time.perf_counter() - began, 0, error)

    visited = np.zeros(maze_matrix.shape, dtype=bool)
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
        for neighbour in open_neighbors(maze_matrix, *current):
            if not visited[neighbour]:
                visited[neighbour] = True
                parent[neighbour] = current
                queue.append(neighbour)

    elapsed = time.perf_counter() - began
    if found:
        path = reconstruct_path(parent, end)
        return make_search_result(ALGORITHM, True, path, explored, elapsed, len(path))
    return make_search_result(ALGORITHM, False, [start], explored, elapsed, 0)
