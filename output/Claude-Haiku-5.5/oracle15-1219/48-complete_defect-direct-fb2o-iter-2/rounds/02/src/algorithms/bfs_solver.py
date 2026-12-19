"""Breadth-first search pathfinder guaranteeing shortest paths."""

import time
from collections import deque

from algorithms.grid_utils import (
    make_result,
    open_neighbors,
    path_to_list,
    prepare_search,
    reconstruct_path,
)

ALGORITHM_NAME = "bfs"


def solve_bfs(maze_matrix, start_point, end_point):
    """Find a shortest path using breadth-first search.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time, error.
    """
    began = time.perf_counter()
    maze, start, end, error = prepare_search(maze_matrix, start_point, end_point)
    if error is not None:
        return make_result(ALGORITHM_NAME, False, [], 0, 0.0, error)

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
        for neighbour in open_neighbors(maze, node):
            if neighbour not in parents:
                parents[neighbour] = node
                queue.append(neighbour)

    elapsed = time.perf_counter() - began
    if found:
        path = reconstruct_path(parents, end)
        return make_result(ALGORITHM_NAME, True, path_to_list(path), explored, elapsed)
    return make_result(
        ALGORITHM_NAME, False, [], explored, elapsed,
        "no path exists from start_point to end_point",
    )
