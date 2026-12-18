"""Breadth-first search pathfinding using a FIFO queue (shortest path)."""

import time
from collections import deque

from algorithms.common import build_search_result, open_neighbors, prepare_search, to_open_grid


def bfs_search(maze_matrix, start_point, end_point):
    """Find a shortest path (in steps) with breadth-first search.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length, search_time and algorithm.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    open_grid = to_open_grid(maze)
    rows, cols = maze.shape

    began = time.perf_counter()
    visited = [[False] * cols for _ in range(rows)]
    parents = {start: None}
    visited[start[0]][start[1]] = True
    queue = deque([start])
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(open_grid, node):
            if not visited[nb[0]][nb[1]]:
                visited[nb[0]][nb[1]] = True
                parents[nb] = node
                queue.append(nb)

    elapsed = time.perf_counter() - began
    return build_search_result("bfs", found, parents, end, explored, elapsed)
