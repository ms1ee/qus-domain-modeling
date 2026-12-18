"""Breadth-first search pathfinding (guarantees the shortest path)."""

import time
from collections import deque

from algorithms.common import (
    make_search_result,
    neighbors,
    prepare_search,
    reconstruct_path,
)


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with a queue-based breadth-first search.

    Returns:
        dict with found_solution, path ([row, col] list), explored_nodes_count,
        path_length (steps) and search_time (seconds).
    Raises:
        ValueError / TypeError on invalid input.
    """
    open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
    if not (open_mask[start] and open_mask[end]):
        return make_search_result(False, [], 0, 0.0)

    shape = open_mask.shape
    began = time.perf_counter()
    queue = deque([start])
    visited = {start}
    parent = {}
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for nb in neighbors(node, shape):
            if nb not in visited and open_mask[nb]:
                visited.add(nb)
                parent[nb] = node
                queue.append(nb)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, start, end) if found else []
    return make_search_result(found, path, explored, elapsed)
