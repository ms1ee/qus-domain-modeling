"""Depth-first search pathfinder using an explicit stack."""

import time

from algorithms.common import (
    coerce_maze,
    validate_search_endpoints,
    open_neighbors,
    reconstruct_path,
    make_search_result,
)


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with stack-based depth-first search.

    The path is reconstructed from the parent links of the search tree, so
    backtracking is implicit: dead ends are abandoned when their stack entries
    are exhausted.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length
        (number of steps) and search_time.
    """
    began = time.perf_counter()
    maze = coerce_maze(maze_matrix)
    start, end = validate_search_endpoints(maze, start_point, end_point)
    rows, cols = maze.shape
    grid = maze.tolist()

    start_node = (start[0], start[1])
    end_node = (end[0], end[1])
    parent = {start_node: None}
    stack = [start_node]
    explored = 0
    found = False

    while stack:
        node = stack.pop()
        explored += 1
        if node == end_node:
            found = True
            break
        for nb in open_neighbors(node, grid, rows, cols):
            if nb not in parent:
                parent[nb] = node
                stack.append(nb)

    path = reconstruct_path(parent, end_node) if found else []
    return make_search_result(found, path, explored, time.perf_counter() - began)
