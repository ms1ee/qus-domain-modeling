"""Breadth-first search pathfinding (guaranteed shortest path)."""

import time
from collections import deque

from algorithms.common import iter_neighbors, prepare_search, reconstruct_path, to_coordinate_list
from config import PATH_VALUE


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with BFS.

    Returns:
        dict with keys: algorithm, found_solution, path (start->end shortest
        path), visit_order (nodes expanded in order), explored_nodes_count,
        path_length, search_time.

    Raises:
        TypeError / ValueError for invalid maze or points.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    shape = maze.shape

    begin = time.perf_counter()
    parents = {start: None}
    queue = deque([start])
    visit_order = []
    found = False

    while queue:
        current = queue.popleft()
        visit_order.append(current)
        if current == end:
            found = True
            break
        for neighbor in iter_neighbors(current[0], current[1], shape):
            if maze[neighbor] == PATH_VALUE and neighbor not in parents:
                parents[neighbor] = current
                queue.append(neighbor)

    elapsed = time.perf_counter() - begin
    path = reconstruct_path(parents, end) if found else []

    return {
        "algorithm": "bfs",
        "found_solution": found,
        "path": to_coordinate_list(path),
        "visit_order": to_coordinate_list(visit_order),
        "explored_nodes_count": len(visit_order),
        "path_length": len(path),
        "search_time": elapsed,
    }
