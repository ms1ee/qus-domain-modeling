"""Depth-first search pathfinder using an explicit stack with parent backtracking."""

import time

from algorithms.common import (
    build_search_result,
    open_grid_of,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


def solve(maze_matrix, start_point, end_point) -> dict:
    """Find a path with DFS.

    Returns a dict with keys: ``found_solution``, ``path`` (list of [row, col]),
    ``explored_nodes_count``, ``path_length`` and ``search_time``.
    The path is not guaranteed to be the shortest one.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    open_grid = open_grid_of(maze)

    begin = time.perf_counter()
    stack = [start]
    parent = {start: None}
    explored = 0
    found = False
    while stack:
        node = stack.pop()  # the stack provides depth-first order and backtracking
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(open_grid, node):
            if nb not in parent:
                parent[nb] = node
                stack.append(nb)
    elapsed = time.perf_counter() - begin

    path = reconstruct_path(parent, end) if found else []
    return build_search_result(found, path, explored, elapsed)
