"""Breadth-first search pathfinder guaranteeing the shortest path."""

import time
from collections import deque

from .common import build_path, open_mask, open_neighbors, path_to_list, to_point


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path from start to end using breadth-first search.

    The returned path runs from end to start (as required by the data format
    specification). explored_nodes_count counts nodes removed from the queue.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length
        (number of steps) and search_time (seconds).
    """
    began = time.perf_counter()
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    grid = open_mask(maze_matrix)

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
        for nb in open_neighbors(grid, node):
            if nb not in parents:
                parents[nb] = node
                queue.append(nb)

    elapsed = time.perf_counter() - began
    if found:
        path = build_path(parents, end)
        return {
            "found_solution": True,
            "path": path_to_list(path),
            "explored_nodes_count": explored,
            "path_length": len(path) - 1,
            "search_time": elapsed,
        }
    return {
        "found_solution": False,
        "path": [],
        "explored_nodes_count": explored,
        "path_length": 0,
        "search_time": elapsed,
    }
