"""Breadth-first search pathfinder (shortest path on unweighted grids)."""

from collections import deque
from time import perf_counter

from .common import (
    DIRECTIONS,
    PATH_VALUE,
    make_solver_result,
    prepare_solver_inputs,
    reconstruct_path,
)


def solve_bfs(maze_matrix, start_point, end_point):
    """Find a shortest path with queue-based breadth-first search.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length (number of steps) and search_time (seconds).
    """
    maze, start, end = prepare_solver_inputs(maze_matrix, start_point, end_point)
    began = perf_counter()
    rows, cols = maze.shape
    visited = {start}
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
        r, c = node
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            nxt = (nr, nc)
            if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH_VALUE and nxt not in visited:
                visited.add(nxt)
                parent[nxt] = node
                queue.append(nxt)

    path = reconstruct_path(parent, end) if found else []
    return make_solver_result("bfs", path, explored, began)
