"""Breadth-first search for shortest paths."""

import time
from collections import deque

from algorithms.common import check_search_inputs, make_result, open_neighbors, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find a shortest path using a FIFO queue.

    ``explored_nodes_count`` counts nodes dequeued (expanded).
    """
    start, end = check_search_inputs(maze_matrix, start_point, end_point)
    maze = maze_matrix

    started = time.perf_counter()
    parent = {start: None}
    queue = deque([start])
    explored = 0
    found = False

    while queue:
        current = queue.popleft()
        explored += 1
        if current == end:
            found = True
            break
        for neighbor in open_neighbors(maze, current):
            if neighbor not in parent:
                parent[neighbor] = current
                queue.append(neighbor)

    path = reconstruct_path(parent, end) if found else []
    elapsed = time.perf_counter() - started
    return make_result("bfs", found, path, explored, elapsed)
