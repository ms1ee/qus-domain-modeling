"""Depth-first search pathfinding."""

import time

from algorithms.grid_utils import (
    PATH_VALUE,
    build_search_result,
    iter_neighbors,
    reconstruct_path,
    validate_search_inputs,
)


def dfs_solve(maze_matrix, start_point, end_point):
    """Find a path with stack-based depth-first search.

    Returns:
        dict with algorithm, found_solution, path, explored_nodes_count,
        path_length, search_time and error.

    Raises:
        TypeError / ValueError for invalid maze or points.
    """
    grid, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    stack = [start]
    parent = {start: None}  # also serves as the visited set
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for neighbor in iter_neighbors(grid.shape, node):
            if neighbor not in parent and grid[neighbor] == PATH_VALUE:
                parent[neighbor] = node
                stack.append(neighbor)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, start, end) if found else []
    return build_search_result("dfs", found, path, explored, elapsed)
