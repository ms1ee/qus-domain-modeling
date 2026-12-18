"""Breadth-first search pathfinding (guarantees shortest path)."""
import time
from collections import deque

from algorithms.common import build_result, open_neighbors, prepare_search, reconstruct_path


def solve(maze_matrix, start_point, end_point):
    """Find the shortest path with breadth-first search.

    Returns:
        Dict with found_solution, path, explored_nodes_count,
        path_length and search_time.

    Raises:
        ValueError: On invalid maze or endpoints.
    """
    arr, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()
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
        for nb in open_neighbors(arr, node):
            if nb not in parents:
                parents[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - t0
    path_nodes = reconstruct_path(parents, end) if found else []
    return build_result(path_nodes, explored, elapsed)
