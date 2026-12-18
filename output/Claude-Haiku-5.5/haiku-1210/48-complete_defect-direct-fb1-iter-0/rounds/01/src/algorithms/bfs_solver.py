"""Breadth-first search pathfinding guaranteeing the shortest path."""

import time
from collections import deque

from maze_utils import make_solver_result, passable_neighbors, prepare_search, reconstruct_path


def solve(maze_matrix, start_point, end_point):
    """Find the shortest path with BFS.

    Returns:
        dict: algorithm, found_solution, path, explored_nodes_count, path_length,
        search_time, error.
    """
    try:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return make_solver_result("bfs", False, [], 0, 0.0, error=str(exc))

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
        for nb in passable_neighbors(maze, node):
            if nb not in parents:
                parents[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parents, end) if found else []
    return make_solver_result("bfs", found, path, explored, elapsed)
