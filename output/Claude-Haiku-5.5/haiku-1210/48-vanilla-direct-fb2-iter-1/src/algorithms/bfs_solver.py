"""Breadth-first search pathfinder that guarantees a shortest path."""
from collections import deque
from time import perf_counter

from algorithms.common import (
    build_error_result,
    build_result,
    open_neighbors,
    prepare_solver_inputs,
    reconstruct_path,
)


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with breadth-first search.

    Returns a dict with found_solution, path ([row, col] list), explored_nodes_count,
    path_length (number of moves), search_time (seconds) and error (None or message).
    """
    try:
        maze, start, end = prepare_solver_inputs(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return build_error_result("bfs", str(exc))

    began = perf_counter()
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
        for neighbor in open_neighbors(maze, node[0], node[1]):
            if neighbor not in parent:
                parent[neighbor] = node
                queue.append(neighbor)
    elapsed = perf_counter() - began

    if not found:
        return build_result("bfs", False, [], explored, elapsed)
    path = reconstruct_path(parent, end)
    return build_result("bfs", True, path, explored, elapsed)
