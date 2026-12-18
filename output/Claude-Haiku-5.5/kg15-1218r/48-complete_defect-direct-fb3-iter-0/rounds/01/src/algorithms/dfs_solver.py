"""Depth-first search pathfinding."""

import time

import numpy as np

from algorithms.common import make_result, open_neighbors, prepare_inputs, reconstruct_path
from config import PATH


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with stack-based depth-first search.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length and search_time. Raises ValueError for invalid inputs.
    """
    maze, start, end = prepare_inputs(maze_matrix, start_point, end_point)
    open_mask = maze == PATH
    rows, cols = maze.shape

    t0 = time.perf_counter()
    visited = np.zeros((rows, cols), dtype=bool)
    parent = {}
    stack = [start]  # stack structure; popping performs backtracking
    visited[start] = True
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(open_mask, node):
            if not visited[nb]:
                visited[nb] = True
                parent[nb] = node
                stack.append(nb)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, start, end) if found else []
    return make_result(found, path, explored, elapsed)
