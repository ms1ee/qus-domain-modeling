"""Depth-first search solver using an explicit stack with backtracking."""

import time

from algorithms.grid_utils import open_neighbors, reconstruct_path


def solve_dfs(maze, start, end):
    """Find a path from start to end with depth-first search.

    Args:
        maze: Validated uint8 maze matrix (0 path, 1 wall).
        start: (row, col) start point, already validated as open.
        end: (row, col) end point, already validated as open.

    Returns:
        dict: found_solution (bool), path (list of (row, col) tuples, empty if not found),
              explored_nodes_count (int), search_time (float seconds).
    """
    began = time.perf_counter()
    parent = {start: None}
    visited = {start}
    stack = [start]
    explored = 0
    found = False

    while stack:
        node = stack.pop()  # backtracking happens implicitly when the stack unwinds
        explored += 1
        if node == end:
            found = True
            break
        for neighbour in open_neighbors(maze, node):
            if neighbour not in visited:
                visited.add(neighbour)
                parent[neighbour] = node
                stack.append(neighbour)

    path = reconstruct_path(parent, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "search_time": time.perf_counter() - began,
    }
