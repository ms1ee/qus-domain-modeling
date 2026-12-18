"""Breadth-first pathfinding that guarantees the shortest path."""

import time
from collections import deque

from algorithms._common import (
    iter_open_neighbors,
    make_result,
    prepare_search,
    reconstruct_path,
)


def solve(maze_matrix, start_point, end_point):
    """Find the shortest path with BFS.

    Returns a dict with found_solution, path (list of [row, col]),
    explored_nodes_count (nodes expanded from the queue), path_length
    (number of coordinates on the path), search_time (seconds) and error.
    """
    began = time.perf_counter()
    try:
        passable, start, end = prepare_search(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return make_result(False, [], 0, time.perf_counter() - began, str(exc))

    grid = passable.tolist()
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
        for nb in iter_open_neighbors(grid, node[0], node[1]):
            if nb not in parents:
                parents[nb] = node
                queue.append(nb)

    elapsed = time.perf_counter() - began
    if not found:
        return make_result(False, [], explored, elapsed, "no path exists between start_point and end_point")
    path = reconstruct_path(parents, start, end)
    return make_result(True, path, explored, elapsed)
