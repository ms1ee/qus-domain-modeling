"""Depth-first search pathfinding with backtracking."""

from time import perf_counter

from algorithms.grid_utils import (
    build_search_result,
    passable_neighbors,
    prepare_search,
    reconstruct_path,
)


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path using an explicit stack; backtracking is implicit in the stack.

    Returns a dict with found_solution, path (start to end), visited_order,
    explored_nodes_count, path_length, search_time, max_frontier_size, error.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = perf_counter()

    stack = [(start, None)]
    parent = {}
    visited_order = []
    max_frontier = 1
    found = False

    while stack:
        node, par = stack.pop()
        if node in parent:
            continue
        parent[node] = par
        visited_order.append(node)
        if node == end:
            found = True
            break
        for neighbour in reversed(passable_neighbors(maze, node)):
            if neighbour not in parent:
                stack.append((neighbour, node))
        if len(stack) > max_frontier:
            max_frontier = len(stack)

    elapsed = perf_counter() - t0
    nodes = reconstruct_path(parent, end) if found else []
    return build_search_result(found, nodes, visited_order, elapsed, max_frontier)
