"""Breadth-first pathfinding returning the shortest path."""

import time
from collections import deque

from utils.grid import build_result, neighbors, prepare_search, reconstruct_path


def solve_bfs(maze_matrix, start_point, end_point):
    """Find a shortest path from start to end with breadth-first search.

    Args:
        maze_matrix: 2D matrix, 0 = path, 1 = wall.
        start_point: [row, col] start coordinate.
        end_point: [row, col] end coordinate.

    Returns:
        dict with found_solution, path, explored_nodes_count, search_time, path_length.

    Raises:
        ValueError: On invalid maze or coordinates.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()

    parent = {start: None}
    queue = deque([start])
    explored = 0
    found = False
    while queue:
        cur = queue.popleft()
        explored += 1
        if cur == end:
            found = True
            break
        for nb in neighbors(maze, *cur):
            if nb not in parent:
                parent[nb] = cur
                queue.append(nb)

    path = reconstruct_path(parent, end) if found else []
    elapsed = time.perf_counter() - t0
    return build_result(found, path, explored, elapsed)
