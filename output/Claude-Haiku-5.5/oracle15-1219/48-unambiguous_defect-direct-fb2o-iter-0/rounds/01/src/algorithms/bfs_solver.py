"""Breadth-first search path finding (guarantees shortest path)."""

import time
from collections import deque

from algorithms.common import build_result, open_neighbors, as_point


def solve_bfs(maze, start, end):
    """Find a shortest path with BFS.

    Returns dict: found, path, explored_nodes_count, search_time, path_length.
    """
    t0 = time.perf_counter()
    start = as_point(start)
    end = as_point(end)

    parents = {start: None}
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
            if nb not in parents:
                parents[nb] = node
                queue.append(nb)

    return build_result(found, parents, end, explored, time.perf_counter() - t0)
