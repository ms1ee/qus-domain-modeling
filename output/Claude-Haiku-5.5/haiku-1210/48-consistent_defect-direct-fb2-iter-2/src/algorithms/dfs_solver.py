"""Depth-first search pathfinding with backtracking."""

import time

from algorithms.common import build_result, iter_neighbors, reconstruct_path


def solve(maze_matrix, start_point, end_point):
    """Find a path with an explicit stack.

    Args:
        maze_matrix: 2D array, 0 = path, 1 = wall (already validated).
        start_point: (row, col) start coordinates.
        end_point: (row, col) end coordinates.

    Returns:
        dict: found_solution, path (from start to end, consecutive cells adjacent),
        explored_nodes_count, path_length (number of cells in path), search_time,
        visited_order (all nodes in the order they were visited).
    """
    start = (int(start_point[0]), int(start_point[1]))
    end = (int(end_point[0]), int(end_point[1]))
    shape = maze_matrix.shape

    t0 = time.perf_counter()
    stack = [(start, None)]  # (node, parent) pairs
    parent = {}
    visited = set()
    visited_order = []
    found = False

    while stack:
        node, par = stack.pop()
        if node in visited:
            continue  # already explored through another branch
        visited.add(node)
        parent[node] = par
        visited_order.append(node)
        if node == end:
            found = True
            break
        for nb in iter_neighbors(node, shape):
            if nb not in visited and maze_matrix[nb[0], nb[1]] == 0:
                stack.append((nb, node))
    elapsed = time.perf_counter() - t0

    # reconstruct_path returns end -> start; reverse to start -> end.
    path = list(reversed(reconstruct_path(parent, end))) if found else []
    return build_result(found, path, visited_order, len(visited), elapsed)
