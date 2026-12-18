"""Breadth-first search pathfinding (guaranteed shortest path on unit costs)."""

import time
from collections import deque

from algorithms.common import iter_neighbors, make_result, prepare_search, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find a shortest path with BFS.

    Returns:
        dict with found_solution, path (start->end), explored_nodes_count,
        path_length, search_time and error.
    """
    grid, start, end, error = prepare_search(maze_matrix, start_point, end_point)
    if error:
        return make_result(False, [], 0, 0, 0.0, error)

    t0 = time.perf_counter()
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
        for nb in iter_neighbors(grid, node):
            if nb not in parent:
                parent[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - t0

    if not found:
        return make_result(False, [], explored, 0, elapsed, "no path found from start to end")
    path = reconstruct_path(parent, start, end)
    return make_result(True, path, explored, len(path), elapsed)
