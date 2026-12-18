"""Breadth-first search pathfinder guaranteeing the shortest path."""

import time
from collections import deque

import numpy as np

from algorithms.common import open_neighbors, reconstruct_path, to_point


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with breadth-first search.

    Returns a dict with keys: found_solution, path, explored_nodes_count,
    path_length, search_time.
    """
    grid = np.asarray(maze_matrix)
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")

    began = time.perf_counter()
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
        for neighbour in open_neighbors(grid, node):
            if neighbour not in parents:
                parents[neighbour] = node
                queue.append(neighbour)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parents, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path),
        "search_time": elapsed,
    }
