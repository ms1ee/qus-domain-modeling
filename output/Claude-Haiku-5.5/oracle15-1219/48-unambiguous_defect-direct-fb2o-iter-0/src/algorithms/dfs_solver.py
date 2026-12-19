"""Depth-first search path finding using an explicit stack."""

import time

from algorithms.common import build_result, open_neighbors, as_point


def solve_dfs(maze, start, end):
    """Find a path with DFS.

    Returns dict: found, path, explored_nodes_count, search_time, path_length.
    """
    t0 = time.perf_counter()
    start = as_point(start)
    end = as_point(end)

    parents = {start: None}
    stack = [start]
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(maze, node[0], node[1]):
            if nb not in parents:
                parents[nb] = node
                stack.append(nb)

    return build_result(found, parents, end, explored, time.perf_counter() - t0)
