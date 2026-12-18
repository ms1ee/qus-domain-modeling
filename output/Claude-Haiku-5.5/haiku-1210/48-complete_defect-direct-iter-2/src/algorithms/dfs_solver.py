"""Depth-first search pathfinding with explicit backtracking."""

import time

import numpy as np

from algorithms.common import iter_open_neighbors, make_result, prepare_search


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path from start to end using depth-first search.

    The search keeps an explicit stack of (node, neighbours, next_index)
    frames. When a node has no unvisited neighbours left, the search
    backtracks by popping its frame. The stack at success is the path.

    Returns:
        dict with keys found_solution, path, explored_nodes_count,
        path_length, search_time and error.
    """
    try:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return make_result(False, [], 0, 0.0, error=str(exc))

    t0 = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    visited[start] = True
    found = start == end
    stack = [(start, list(iter_open_neighbors(maze, start)), 0)]
    explored = 1

    while stack and not found:
        node, neighbors, index = stack[-1]
        if index >= len(neighbors):
            stack.pop()  # dead end: backtrack
            continue
        stack[-1] = (node, neighbors, index + 1)
        nxt = neighbors[index]
        if visited[nxt]:
            continue
        visited[nxt] = True
        explored += 1
        stack.append((nxt, list(iter_open_neighbors(maze, nxt)), 0))
        if nxt == end:
            found = True

    elapsed = time.perf_counter() - t0
    path = [frame[0] for frame in stack] if found else []
    return make_result(found, path, explored, elapsed)
