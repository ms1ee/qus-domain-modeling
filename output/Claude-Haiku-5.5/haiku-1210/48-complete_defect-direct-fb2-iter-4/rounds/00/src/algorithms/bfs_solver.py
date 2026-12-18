"""Breadth-first pathfinding using a queue; guarantees shortest paths."""

import time
from collections import deque

from algorithms.common import check_search_inputs, make_result, neighbors4, reconstruct_path
from config import PASSAGE


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with breadth-first search.

    Returns:
        dict with algorithm, found_solution, path ([row, col] list),
        explored_nodes_count, path_length (number of cells), search_time
        (seconds) and error (None on success).

    Raises:
        TypeError / ValueError for invalid maze or coordinates.
    """
    maze, start, end = check_search_inputs(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    parent = {start: None}
    queue = deque([start])
    explored = 0
    found = False

    while queue:
        current = queue.popleft()
        explored += 1
        if current == end:
            found = True
            break
        for nb in neighbors4(current, maze.shape):
            if maze[nb] == PASSAGE and nb not in parent:
                parent[nb] = current
                queue.append(nb)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return make_result("bfs", found, path, explored, elapsed)
