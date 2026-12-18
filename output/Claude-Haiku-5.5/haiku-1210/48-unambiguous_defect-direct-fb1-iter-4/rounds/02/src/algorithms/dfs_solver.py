"""Depth-first search pathfinder using an explicit stack."""

import numpy as np

from algorithms.common import check_maze, open_neighbors, reconstruct_path, validate_endpoints


def solve(maze_matrix, start_point, end_point):
    """Find a path with DFS.

    Returns (path, explored_nodes_count). The path is a list of (row, col)
    tuples; it is empty when no path exists. Raises ValueError/TypeError on
    invalid input.
    """
    maze = check_maze(maze_matrix)
    start, end = validate_endpoints(maze, start_point, end_point)

    visited = np.zeros(maze.shape, dtype=bool)
    parent = {}
    stack = [start]
    visited[start] = True
    explored = 0

    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            return reconstruct_path(parent, start, end), explored
        for neighbour in open_neighbors(maze, node):
            if not visited[neighbour]:
                visited[neighbour] = True
                parent[neighbour] = node
                stack.append(neighbour)

    return [], explored
