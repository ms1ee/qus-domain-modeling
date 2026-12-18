"""Depth-first search pathfinder with explicit backtracking.

The stack holds the current path. When a node has no unvisited neighbour
the search backtracks by popping it. Explored nodes = nodes marked visited.
"""

import time

from maze_validator import get_open_neighbors

from .search_common import make_result, prepare_search


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with DFS.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time and error.
    """
    began = time.perf_counter()
    grid, start, end, error = prepare_search(maze_matrix, start_point, end_point)
    if error is not None:
        return make_result(False, [], 0, 0.0, error)

    visited = {start}
    explored = 1
    stack = [start]
    found = False
    while stack:
        node = stack[-1]
        if node == end:
            found = True
            break
        next_node = None
        for neighbor in get_open_neighbors(grid, node):
            if neighbor not in visited:
                next_node = neighbor
                break
        if next_node is None:
            stack.pop()  # backtrack
            continue
        visited.add(next_node)
        explored += 1
        stack.append(next_node)

    elapsed = time.perf_counter() - began
    return make_result(found, stack if found else [], explored, elapsed)
