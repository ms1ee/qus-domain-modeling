"""Breadth-first search pathfinder guaranteeing the shortest path."""

import time
from collections import deque

from algorithms.common import (
    make_result,
    passable_neighbors,
    prepare_search,
    reconstruct_path,
    to_grid,
)


def solve(maze_matrix, start_point, end_point):
    """Find the shortest path from start_point to end_point using BFS.

    Returns a dict with keys: found_solution, path (end -> start ordered list of
    [row, col]), explored_nodes_count, path_length, search_time, visit_order
    (nodes in expansion order).
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    grid = to_grid(maze)

    began = time.perf_counter()
    queue = deque([start])
    parent = {start: None}
    expansion_order = []
    found = False

    while queue:
        node = queue.popleft()
        expansion_order.append([node[0], node[1]])
        if node == end:
            found = True
            break
        for nb in passable_neighbors(grid, node):
            if nb not in parent:
                parent[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, len(expansion_order), elapsed, expansion_order)
