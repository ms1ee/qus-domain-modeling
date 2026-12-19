"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from .common import iter_neighbors, make_result, prepare_search, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with queue-based breadth-first search.

    Nodes are marked visited when enqueued, which guarantees that each node's
    parent link comes from a shortest route.

    Args:
        maze_matrix: 2D maze (0 = passable, nonzero = wall).
        start_point: ``[row, column]`` start coordinate.
        end_point: ``[row, column]`` end coordinate.

    Returns:
        dict: algorithm, found_solution, path, explored_nodes_count,
        search_time, path_length, error.
    """
    started = time.perf_counter()
    try:
        passable, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return make_result("bfs", [], 0, time.perf_counter() - started, str(exc))

    shape = passable.shape
    visited = np.zeros(shape, dtype=bool)
    parents = {start: None}
    visited[start] = True
    queue = deque([start])
    explored = 0
    reached = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            reached = True
            break
        for nb in iter_neighbors(node, shape):
            if passable[nb] and not visited[nb]:
                visited[nb] = True
                parents[nb] = node
                queue.append(nb)

    path = reconstruct_path(parents, end) if reached else []
    return make_result("bfs", path, explored, time.perf_counter() - started)
