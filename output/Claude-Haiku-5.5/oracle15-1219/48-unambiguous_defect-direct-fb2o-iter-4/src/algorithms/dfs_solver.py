"""Depth-first search pathfinding."""

import time

from algorithms._common import build_path, make_result, open_neighbors, prepare_search


def solve(maze_matrix, start_point, end_point):
    """Find a path using an explicit stack (depth-first search).

    Returns:
        dict: found_solution, path ([row, col] list), explored_nodes_count,
        path_length (number of coordinates in path), search_time (seconds).

    Raises:
        ValueError: On invalid maze or endpoints.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    stack = [start]
    parents = {start: None}  # doubles as the visited set
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(maze, node):
            if nb not in parents:
                parents[nb] = node
                stack.append(nb)

    elapsed = time.perf_counter() - began
    path = build_path(parents, start, end) if found else []
    return make_result(found, path, explored, elapsed)
