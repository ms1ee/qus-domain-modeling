"""Depth-first search pathfinder using an explicit stack with backtracking."""
from time import perf_counter

from algorithms.common import (
    build_error_result,
    build_result,
    open_neighbors,
    prepare_solver_inputs,
    reconstruct_path,
)


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with depth-first search.

    Returns a dict with found_solution, path ([row, col] list), explored_nodes_count,
    path_length (number of moves), search_time (seconds) and error (None or message).
    The path is valid but not guaranteed to be the shortest.
    """
    try:
        maze, start, end = prepare_solver_inputs(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return build_error_result("dfs", str(exc))

    began = perf_counter()
    parent = {}
    stack = [(start, None)]
    explored = 0
    found = False
    while stack:
        node, from_node = stack.pop()
        if node in parent:
            continue
        parent[node] = from_node
        explored += 1
        if node == end:
            found = True
            break
        for neighbor in open_neighbors(maze, node[0], node[1]):
            if neighbor not in parent:
                stack.append((neighbor, node))
    elapsed = perf_counter() - began

    if not found:
        return build_result("dfs", False, [], explored, elapsed)
    path = reconstruct_path(parent, end)
    return build_result("dfs", True, path, explored, elapsed)
