"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from utils.grid_utils import (
    build_result,
    iter_open_neighbors,
    prepare_search,
    reconstruct_path,
)


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with a queue-based breadth-first search.

    Returns a dict with found_solution, path (start -> end list of [row, col]),
    explored_nodes_count, path_length (number of cells in path), search_time
    and visit_order.

    Raises:
        ValueError: on invalid maze, points or endpoints that are walls.
    """
    maze, start, end, mask = prepare_search(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    parent = {start: None}
    queue = deque([start])
    visit_order = []
    found = False

    while queue:
        node = queue.popleft()
        visit_order.append(node)
        if node == end:
            found = True
            break
        for nb in iter_open_neighbors(mask, node):
            if nb not in parent:
                parent[nb] = node
                queue.append(nb)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, end) if found else []
    return build_result(found, path, len(visit_order), elapsed, visit_order)
