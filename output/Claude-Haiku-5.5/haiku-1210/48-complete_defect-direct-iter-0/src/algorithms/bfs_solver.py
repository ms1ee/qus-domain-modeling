"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque
from typing import Any, Dict

from algorithms.common import build_result, neighbors, prepare_search, reconstruct_path


def solve_bfs(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find the shortest path with a FIFO queue.

    Nodes are expanded in order of distance from the start, so the first time
    the end is reached the path is guaranteed to be shortest.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time (seconds) and error (None on success).
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()
    queue = deque([start])
    parents = {start: None}
    explored = 0
    found = False
    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for nb in neighbors(maze, node):
            if nb not in parents:
                parents[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parents, end) if found else []
    return build_result(found, path, explored, elapsed)
