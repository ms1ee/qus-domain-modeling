"""Breadth-first search solver guaranteeing the shortest path."""

import time
from collections import deque

from algorithms.grid_utils import open_neighbors, reconstruct_path


def solve_bfs(maze, start, end):
    """Find a shortest path from start to end with breadth-first search.

    Args:
        maze: Validated uint8 maze matrix (0 path, 1 wall).
        start: (row, col) start point, already validated as open.
        end: (row, col) end point, already validated as open.

    Returns:
        dict: found_solution (bool), path (list of (row, col) tuples, empty if not found),
              explored_nodes_count (int), search_time (float seconds).
    """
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
        for neighbour in open_neighbors(maze, node):
            if neighbour not in parent:
                parent[neighbour] = node
                queue.append(neighbour)

    path = reconstruct_path(parent, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "search_time": time.perf_counter() - began,
    }
