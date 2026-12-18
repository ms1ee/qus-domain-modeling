"""Breadth-first pathfinding that guarantees the shortest path."""

import time
from collections import deque

from algorithms.common import make_search_result, open_neighbors, prepare_search, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Search for the shortest path with breadth-first search.

    Returns:
        dict with ``found_solution``, ``path`` (shortest list of [row, col]),
        ``explored_nodes_count``, ``path_length`` and ``search_time``.

    Raises:
        ValueError: for invalid maze or endpoint inputs.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    parent = {}
    visited = {start}
    queue = deque([start])
    explored = 0
    found = False

    while queue:
        cur = queue.popleft()
        explored += 1
        if cur == end:
            found = True
            break
        for nb in open_neighbors(maze, cur[0], cur[1]):
            if nb not in visited:
                visited.add(nb)
                parent[nb] = cur
                queue.append(nb)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, start, end) if found else []
    return make_search_result(found, path, explored, elapsed)
