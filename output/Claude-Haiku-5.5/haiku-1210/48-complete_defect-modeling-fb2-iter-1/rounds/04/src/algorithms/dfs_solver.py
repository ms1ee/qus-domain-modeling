"""Depth-first search pathfinding with explicit stack backtracking."""

import time

from algorithms.common import build_result, open_neighbors, prepare_search


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path from start to end using DFS.

    The search stack always holds the current candidate path. When a dead end
    is reached the top node is popped (backtracking). Returns a dict with
    found_solution, path, explored_nodes_count, search_time and path_length.
    """
    start, end = prepare_search(maze_matrix, start_point, end_point)
    grid = maze_matrix.tolist()

    began = time.perf_counter()
    stack = [start]
    visited = {start}
    found = False
    while stack:
        node = stack[-1]
        if node == end:
            found = True
            break
        next_node = None
        for neighbor in open_neighbors(grid, node):
            if neighbor not in visited:
                next_node = neighbor
                break
        if next_node is None:
            stack.pop()  # dead end: backtrack
            continue
        visited.add(next_node)
        stack.append(next_node)
    elapsed = time.perf_counter() - began

    path = list(stack) if found else []
    return build_result(found, path, len(visited), elapsed)
