"""Breadth-first search path finding.

Expands the frontier layer by layer with a FIFO queue, so the first time
the end point is reached the path is a shortest path in cell count.
"""

import time
from collections import deque

from algorithms.common import iter_neighbors, make_result, prepare_search, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find a shortest path from start to end with breadth-first search.

    Returns:
        dict: found_solution, path, explored_nodes_count, path_length, search_time.

    Raises:
        ValueError: If inputs are invalid.
    """
    grid, rows, cols, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    parents = {start: None}
    queue = deque([start])
    explored = 0
    found = False
    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for nb in iter_neighbors(grid, rows, cols, node):
            if nb not in parents:
                parents[nb] = node
                queue.append(nb)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parents, end) if found else []
    return make_result(found, path, explored, elapsed)
