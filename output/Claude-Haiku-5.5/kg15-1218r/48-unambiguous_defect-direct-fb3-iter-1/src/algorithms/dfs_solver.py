"""Depth-first search pathfinding."""

import time

from .common import (
    build_result,
    iter_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)

ALGORITHM_NAME = "dfs"


def solve(maze_matrix, start_point, end_point):
    """Find a path using stack-based depth-first search.

    The returned path is a valid path but not necessarily the shortest one.
    """
    try:
        grid, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return build_result(ALGORITHM_NAME, False, [], 0, 0.0, error=str(exc))

    t0 = time.perf_counter()
    stack = [start]
    parents = {start: None}
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for neighbour in iter_neighbors(grid, node):
            if neighbour not in parents:
                parents[neighbour] = node
                stack.append(neighbour)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parents, end) if found else []
    return build_result(ALGORITHM_NAME, found, path, explored, elapsed)
