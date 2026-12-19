"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.common import (
    MazeError,
    open_neighbors,
    prepare_inputs,
    reconstruct_path,
    solver_result,
)


def bfs_solve(maze_matrix, start_point, end_point):
    """Find a shortest path with queue-based breadth-first search.

    Returns:
        dict with success, algorithm, found_solution, path, explored_nodes_count,
        path_length, search_time, error.
    """
    try:
        maze, start, end = prepare_inputs(maze_matrix, start_point, end_point)
    except MazeError as exc:
        return solver_result("bfs", error=str(exc))

    t0 = time.perf_counter()
    parent = {start: None}
    visited = np.zeros(maze.shape, dtype=bool)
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
        for nb in open_neighbors(maze, node[0], node[1]):
            if not visited[nb]:
                visited[nb] = True
                parent[nb] = node
                queue.append(nb)

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, end) if found else []
    return solver_result("bfs", found, path, explored, elapsed)
