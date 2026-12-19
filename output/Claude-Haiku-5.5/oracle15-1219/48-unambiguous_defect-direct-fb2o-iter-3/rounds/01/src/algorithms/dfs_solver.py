"""Depth-first search pathfinding using an explicit stack."""

import time

import numpy as np

from algorithms.common import as_point, build_result, open_neighbors, reconstruct_path


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with DFS. Returns found_solution, path, explored_nodes_count, path_length, search_time."""
    maze = np.asarray(maze_matrix, dtype=np.uint8)
    start = as_point(start_point)
    end = as_point(end_point)

    t0 = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    parent = {}
    stack = [start]
    visited[start] = True
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for neighbour in open_neighbors(maze, node[0], node[1]):
            if not visited[neighbour]:
                visited[neighbour] = True
                parent[neighbour] = node
                stack.append(neighbour)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, start, end) if found else []
    return build_result(path, explored, elapsed)
