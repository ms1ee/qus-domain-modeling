"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms.common import make_result, neighbors, prepare_search, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find a shortest path with queue-based breadth-first search.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time and error.
    """
    try:
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return make_result(False, [], 0, 0.0, str(exc))

    cells = grid.tolist()
    parents = {start: None}
    visited = {start}
    queue = deque([start])
    explored = 0

    t0 = time.perf_counter()
    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            break
        for nb in neighbors(cells, node[0], node[1]):
            if nb not in visited:
                visited.add(nb)
                parents[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parents, start, end)
    return make_result(bool(path), path, explored, elapsed)
