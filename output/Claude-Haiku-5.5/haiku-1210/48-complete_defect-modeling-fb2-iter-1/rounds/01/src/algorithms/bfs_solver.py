"""Breadth-first search pathfinding (guaranteed shortest path on unit-cost grids)."""

import time
from collections import deque

from algorithms.common import build_result, open_neighbors, prepare_search, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path from start to end using BFS.

    Returns a dict with found_solution, path, explored_nodes_count,
    search_time and path_length.
    """
    start, end = prepare_search(maze_matrix, start_point, end_point)
    grid = maze_matrix.tolist()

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
        for neighbor in open_neighbors(grid, node):
            if neighbor not in parents:
                parents[neighbor] = node
                queue.append(neighbor)
    elapsed = time.perf_counter() - began

    nodes = reconstruct_path(parents, end) if found else []
    return build_result(found, nodes, explored, elapsed)
