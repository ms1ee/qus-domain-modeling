"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms.common import make_result, open_neighbors, prepare_search, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path using a FIFO queue.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length, search_time.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    parent = {start: None}
    queue = deque([start])
    explored = 0
    found = False
    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for neighbor in open_neighbors(maze, node):
            if neighbor not in parent:
                parent[neighbor] = node
                queue.append(neighbor)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, explored, elapsed)
