"""Depth-first-search path finding with backtracking."""

import time

import numpy as np

from algorithms.common import (
    as_maze_array,
    build_result,
    check_endpoints,
    open_neighbors,
    to_coordinate_list,
)


def dfs_solve(maze_matrix, start_point, end_point):
    """Find a path using an explicit DFS stack.

    The stack always holds a continuous path from start to the current node,
    so on success the stack itself is the (non-optimal) solution path.

    Returns:
        dict with found_solution, path (start to end), explored_nodes_count
        (number of nodes marked visited), path_length (number of cells),
        search_time (seconds) and visit_order (first-visit order of all nodes).
    """
    maze = as_maze_array(maze_matrix)
    start, end = check_endpoints(maze, start_point, end_point)

    began = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    visited[start] = True
    stack = [start]
    visit_order = [start]
    explored = 1
    found = False

    while stack:
        node = stack[-1]
        if node == end:
            found = True
            break
        next_node = None
        for nb in open_neighbors(maze, node):
            if not visited[nb]:
                visited[nb] = True
                stack.append(nb)
                visit_order.append(nb)
                explored += 1
                next_node = nb
                break
        if next_node is None:
            stack.pop()  # backtrack

    elapsed = time.perf_counter() - began
    path = list(stack) if found else []
    result = build_result(found, path, explored, elapsed)
    result["visit_order"] = to_coordinate_list(visit_order)
    return result
