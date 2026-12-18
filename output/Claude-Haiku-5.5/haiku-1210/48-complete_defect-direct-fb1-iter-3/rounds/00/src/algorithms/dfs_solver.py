"""Depth-first search pathfinding with parent-link backtracking."""

import time

from algorithms.common import build_result, open_neighbors, reconstruct_path


def solve_dfs(maze, start, end):
    """Find a path with a stack-based depth-first search.

    Nodes are marked visited when pushed, which keeps memory low. Each node
    stores its parent so the discovered path can be rebuilt by backtracking.

    Returns:
        dict with found_solution, path (list of (row, col) tuples),
        explored_nodes_count, path_length and search_time.
    """
    begin = time.perf_counter()
    visited = {start}
    parent = {}
    stack = [start]
    explored = 0
    found = False

    while stack:
        current = stack.pop()
        explored += 1
        if current == end:
            found = True
            break
        for neighbor in open_neighbors(maze, current):
            if neighbor not in visited:
                visited.add(neighbor)
                parent[neighbor] = current
                stack.append(neighbor)

    path = reconstruct_path(parent, start, end) if found else []
    return build_result(found, path, explored, time.perf_counter() - begin)
