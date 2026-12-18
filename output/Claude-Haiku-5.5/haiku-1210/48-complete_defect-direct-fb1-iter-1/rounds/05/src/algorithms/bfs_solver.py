"""Breadth-first search maze solver guaranteeing shortest paths."""

import time
from collections import deque

import numpy as np

from algorithms.common import (
    build_result,
    open_neighbors,
    reconstruct_path,
    validate_search_inputs,
)


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path from start to end using BFS.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length, search_time and error.
    """
    began = time.perf_counter()
    start, end, error = validate_search_inputs(maze_matrix, start_point, end_point)
    if error is not None:
        return build_result(False, [], 0, time.perf_counter() - began, error)

    open_mask = np.asarray(maze_matrix) == 0
    visited = np.zeros(open_mask.shape, dtype=bool)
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
        for neighbor in open_neighbors(open_mask, current[0], current[1]):
            if not visited[neighbor]:
                visited[neighbor] = True
                parent[neighbor] = current
                queue.append(neighbor)

    path = reconstruct_path(parent, start, end) if found else []
    return build_result(found, path, explored, time.perf_counter() - began)
