"""Breadth-first search pathfinder; guarantees a shortest path."""

from collections import deque

import numpy as np

from algorithms.common import check_maze, open_neighbors, reconstruct_path, validate_endpoints


def solve(maze_matrix, start_point, end_point):
    """Find a shortest path with BFS.

    Returns (path, explored_nodes_count). The path is a list of (row, col)
    tuples; it is empty when no path exists. Raises ValueError/TypeError on
    invalid input.
    """
    maze = check_maze(maze_matrix)
    start, end = validate_endpoints(maze, start_point, end_point)

    visited = np.zeros(maze.shape, dtype=bool)
    parent = {}
    queue = deque([start])
    visited[start] = True
    explored = 0

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            return reconstruct_path(parent, start, end), explored
        for neighbour in open_neighbors(maze, node):
            if not visited[neighbour]:
                visited[neighbour] = True
                parent[neighbour] = node
                queue.append(neighbour)

    return [], explored
