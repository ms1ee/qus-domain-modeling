"""Depth-first search pathfinding with backtracking."""

import time

import numpy as np

from algorithms._common import build_result, iter_neighbors, validate_search_inputs
from config import PATH_VALUE


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with an explicit-stack DFS.

    Returns a dict with found_solution, path (the full walk in visiting order,
    including backtracking steps, so consecutive coordinates are always
    adjacent), solution_path (start->end stack path), explored_nodes_count,
    path_length (number of steps in solution_path) and search_time.
    """
    matrix, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
    rows, cols = matrix.shape
    began = time.perf_counter()

    visited = np.zeros((rows, cols), dtype=bool)  # visit status matrix
    stack = [start]
    visited[start] = True
    walk = [start]
    explored = 1

    while stack:
        current = stack[-1]
        if current == end:
            break
        next_node = None
        for nb in iter_neighbors(current, (rows, cols)):
            if not visited[nb] and matrix[nb] == PATH_VALUE:
                next_node = nb
                break
        if next_node is not None:
            visited[next_node] = True
            explored += 1
            stack.append(next_node)
            walk.append(next_node)
        else:
            stack.pop()
            if stack:
                walk.append(stack[-1])

    elapsed = time.perf_counter() - began
    found = bool(stack) and stack[-1] == end
    return build_result(found, walk, stack if found else [], explored, elapsed)
