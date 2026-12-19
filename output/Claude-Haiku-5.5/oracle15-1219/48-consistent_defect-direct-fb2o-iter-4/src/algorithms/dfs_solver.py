"""Depth-first search path finding.

The returned path is the actual depth-first walk: every node entered is
appended, and every backtrack step re-appends the parent node. Consecutive
coordinates are therefore always adjacent (distance 1), the walk starts at the
start point and ends at the end point, and it contains only path cells.
"""

import time

import numpy as np

from algorithms.common import (
    iter_open_neighbors,
    prepare_search,
    to_coordinate_list,
)


def dfs_solve(maze_matrix, start_point, end_point):
    """Find a path from start to end with depth-first search and backtracking.

    Returns a dict with: found_solution, path (walk from start to end, []
    if none), explored_nodes_count (distinct nodes visited), path_length
    (number of entries in path), search_time (seconds), and visited_order
    (distinct nodes in first-visit order).
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    visited = np.zeros(maze.shape, dtype=bool)
    visited[start] = True
    order = [start]
    walk = [start]
    found = start == end
    stack = [(start, iter(list(iter_open_neighbors(maze, start[0], start[1]))))]

    while stack and not found:
        node, neighbors = stack[-1]
        moved = False
        for neighbor in neighbors:
            if visited[neighbor]:
                continue
            visited[neighbor] = True
            order.append(neighbor)
            walk.append(neighbor)
            if neighbor == end:
                found = True
                break
            stack.append(
                (neighbor, iter(list(iter_open_neighbors(maze, neighbor[0], neighbor[1]))))
            )
            moved = True
            break
        if found:
            break
        if not moved:
            # Dead end: backtrack to the parent and record the step.
            stack.pop()
            if stack:
                walk.append(stack[-1][0])

    elapsed = time.perf_counter() - began
    path = to_coordinate_list(walk) if found else []

    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": len(order),
        "path_length": len(path),
        "search_time": elapsed,
        "visited_order": to_coordinate_list(order),
    }
