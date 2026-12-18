"""Depth-first search pathfinder with explicit stack and backtracking."""

import time

from algorithms.common import (
    make_result,
    passable_neighbors,
    prepare_search,
    reconstruct_path,
    to_grid,
)


def solve(maze_matrix, start_point, end_point):
    """Find a path from start_point to end_point using depth-first search.

    Returns a dict with keys: found_solution, path (end -> start ordered list of
    [row, col]), explored_nodes_count, path_length, search_time, visit_order
    (nodes in first-visit order) and search_trail (including backtracking steps).
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    grid = to_grid(maze)

    began = time.perf_counter()
    stack = [start]
    visited = {start}
    parent = {start: None}
    visit_order = [[start[0], start[1]]]
    search_trail = [[start[0], start[1]]]
    found = False

    while stack:
        node = stack[-1]
        if node == end:
            found = True
            break
        pending = [nb for nb in passable_neighbors(grid, node) if nb not in visited]
        if pending:
            nxt = pending[0]
            visited.add(nxt)
            parent[nxt] = node
            stack.append(nxt)
            visit_order.append([nxt[0], nxt[1]])
            search_trail.append([nxt[0], nxt[1]])
        else:
            stack.pop()  # backtrack
            if stack:
                search_trail.append([stack[-1][0], stack[-1][1]])
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    result = make_result(found, path, len(visited), elapsed, visit_order)
    result["search_trail"] = search_trail
    return result
