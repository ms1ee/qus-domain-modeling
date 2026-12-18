"""Depth-first search pathfinding."""

import time

from grid_utils import neighbors, reconstruct_path


def solve(maze_matrix, start_point, end_point):
    """Find a path with a stack-based depth-first search.

    Returns dict: found_solution, path ([[r, c], ...] start to end),
    explored_nodes_count, path_length (cells in path), search_time (seconds).
    """
    started = time.perf_counter()
    start = tuple(start_point)
    end = tuple(end_point)
    parents = {}
    stack = [(start, None)]
    explored = 0
    found = False
    while stack:
        node, parent = stack.pop()
        if node in parents:
            continue
        parents[node] = parent
        explored += 1
        if node == end:
            found = True
            break
        for nxt in neighbors(maze_matrix, node):
            if nxt not in parents:
                stack.append((nxt, node))
    path = reconstruct_path(parents, end) if found else []
    elapsed = time.perf_counter() - started
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }
