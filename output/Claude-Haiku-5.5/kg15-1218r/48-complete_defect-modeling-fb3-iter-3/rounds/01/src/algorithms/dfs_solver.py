"""Depth-first search pathfinding using an explicit stack."""
import time

from algorithms.common import build_result, open_neighbors, prepare_search, reconstruct_path


def solve(maze_matrix, start_point, end_point):
    """Find a path with stack-based depth-first search.

    Returns:
        Dict with found_solution, path, explored_nodes_count,
        path_length and search_time.

    Raises:
        ValueError: On invalid maze or endpoints.
    """
    arr, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()
    parents = {start: None}
    pushed = {start}
    stack = [start]
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(arr, node):
            if nb not in pushed:
                pushed.add(nb)
                parents[nb] = node
                stack.append(nb)
    elapsed = time.perf_counter() - t0
    path_nodes = reconstruct_path(parents, end) if found else []
    return build_result(path_nodes, explored, elapsed)
