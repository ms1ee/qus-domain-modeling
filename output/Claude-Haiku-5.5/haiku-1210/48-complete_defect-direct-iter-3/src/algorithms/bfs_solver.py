"""Breadth-first search pathfinding (shortest path on unit-cost grids)."""

import time
from collections import deque

from algorithms.common import make_result, passable_neighbors, prepare_search, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path using queue-based breadth-first search.

    Args:
        maze_matrix: 2-D matrix of 0 (passage) and 1 (wall).
        start_point: [row, column] starting coordinate.
        end_point: [row, column] target coordinate.

    Returns:
        dict: found_solution, path, explored_nodes_count, path_length
        (number of coordinates on the path), search_time (seconds).

    Raises:
        ValueError: If the inputs are invalid.
    """
    grid, start, end = prepare_search(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    parents = {start: None}
    queue = deque([start])
    explored = 0
    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            break
        for neighbor in passable_neighbors(grid, node[0], node[1]):
            if neighbor not in parents:
                parents[neighbor] = node
                queue.append(neighbor)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parents, start, end)
    return make_result(path, explored, elapsed)
