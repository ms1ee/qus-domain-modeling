"""Breadth-first search pathfinder guaranteeing the shortest path."""

import time
from collections import deque

from utils.grid import build_result, open_neighbors, prepare_search, reconstruct_path


def solve(maze_matrix, start_point, end_point):
    """Find the shortest path from start to end using BFS.

    Returns:
        dict with found_solution, path (shortest start->end list of [row, col]),
        explored_nodes_count, path_length (number of cells) and search_time.
    """
    open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)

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
        for nb in open_neighbors(open_mask, node[0], node[1]):
            if nb not in parents:
                parents[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parents, end) if found else []
    return build_result(found, path, explored, elapsed)
