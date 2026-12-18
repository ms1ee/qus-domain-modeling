"""Breadth-first-search path finding (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms.common import as_maze_array, build_result, check_endpoints, open_neighbors, reconstruct_path


def bfs_solve(maze_matrix, start_point, end_point):
    """Find the shortest path using a FIFO queue.

    A node counts as explored once it is marked visited (enqueued), matching the
    visit-status-matrix definition used by the other solvers.

    Returns:
        dict with found_solution, path (start to end, shortest), explored_nodes_count
        (nodes marked visited), path_length (number of cells) and search_time.
    """
    maze = as_maze_array(maze_matrix)
    start, end = check_endpoints(maze, start_point, end_point)

    began = time.perf_counter()
    parent = {start: None}
    queue = deque([start])
    explored = 1
    found = False

    while queue:
        node = queue.popleft()
        if node == end:
            found = True
            break
        for nb in open_neighbors(maze, node):
            if nb not in parent:
                parent[nb] = node
                queue.append(nb)
                explored += 1

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, end) if found else []
    return build_result(found, path, explored, elapsed)
