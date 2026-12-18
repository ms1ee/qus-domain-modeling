"""Breadth-first search pathfinding (guaranteed shortest path)."""

import time
from collections import deque

import numpy as np

from algorithms.common import (
    build_solver_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path using a FIFO queue.

    Returns:
        dict with keys success, found_solution, path, explored_nodes_count,
        path_length, search_time and error.
    """
    try:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return build_solver_result(False, [], 0, 0.0, str(exc))

    began = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    parents = {start: None}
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
        for neighbour in open_neighbors(maze, node):
            if not visited[neighbour]:
                visited[neighbour] = True
                parents[neighbour] = node
                queue.append(neighbour)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parents, end) if found else []
    return build_solver_result(found, path, explored, elapsed)
