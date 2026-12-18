"""Depth-first search pathfinder using an explicit stack."""

import time

import numpy as np

from algorithms.common import open_neighbors, reconstruct_path, to_point


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with depth-first search.

    Returns a dict with keys: found_solution, path, explored_nodes_count,
    path_length, search_time. The path is not guaranteed to be the shortest.
    """
    grid = np.asarray(maze_matrix)
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")

    began = time.perf_counter()
    parents = {start: None}   # visited nodes with backtracking links
    stack = [start]
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for neighbour in open_neighbors(grid, node):
            if neighbour not in parents:
                parents[neighbour] = node
                stack.append(neighbour)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parents, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path),
        "search_time": elapsed,
    }
