"""Depth-first search pathfinding."""

import time

from algorithms.common import make_result, passable_neighbors, prepare_search, reconstruct_path


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path using stack-based depth-first search.

    Args:
        maze_matrix: 2-D matrix of 0 (passage) and 1 (wall).
        start_point: [row, column] starting coordinate.
        end_point: [row, column] target coordinate.

    Returns:
        dict: found_solution, path, explored_nodes_count, path_length
        (number of coordinates on the path), search_time (seconds).

    Raises:
        ValueError: If the inputs are invalid.
    """
    grid, start, end = prepare_search(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    parents = {start: None}
    visited_order = {start}
    stack = [start]
    explored = 0
    while stack:
        node = stack.pop()  # backtracking happens implicitly when neighbours run out
        explored += 1
        if node == end:
            break
        for neighbor in passable_neighbors(grid, node[0], node[1]):
            if neighbor not in visited_order:
                visited_order.add(neighbor)
                parents[neighbor] = node
                stack.append(neighbor)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parents, start, end)
    return make_result(path, explored, elapsed)
