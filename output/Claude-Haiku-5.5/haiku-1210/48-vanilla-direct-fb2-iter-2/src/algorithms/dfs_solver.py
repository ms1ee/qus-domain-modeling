"""Depth-first search pathfinding."""

import time

from algorithms.common import make_result, open_neighbors, prepare_search, reconstruct_path


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with stack-based depth-first search.

    The stack realises backtracking: when a branch is exhausted the search
    returns to the most recent unexplored node. The returned path is the
    search-tree path, which is valid but not necessarily the shortest.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length, search_time.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    parent = {start: None}
    stack = [start]
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for neighbor in open_neighbors(maze, node):
            if neighbor not in parent:
                parent[neighbor] = node
                stack.append(neighbor)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, explored, elapsed)
