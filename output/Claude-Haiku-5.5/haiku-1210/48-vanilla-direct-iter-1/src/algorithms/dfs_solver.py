"""Iterative depth-first pathfinding with explicit backtracking."""

import time

import numpy as np

from utils.grid import build_result, neighbors, prepare_search


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path from start to end with depth-first search.

    The current path is kept on a stack; dead ends trigger backtracking by
    popping the path. Nodes are marked visited once to guarantee termination.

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

    visited = np.zeros(maze.shape, dtype=bool)
    visited[start] = True
    explored = 1
    path = [start]
    found = start == end

    if not found:
        stack = [iter(neighbors(maze, *start))]
        while stack:
            nxt = next(stack[-1], None)
            if nxt is None:
                stack.pop()   # backtrack
                path.pop()
                continue
            if visited[nxt]:
                continue
            visited[nxt] = True
            explored += 1
            path.append(nxt)
            if nxt == end:
                found = True
                break
            stack.append(iter(neighbors(maze, *nxt)))

    elapsed = time.perf_counter() - t0
    return build_result(found, path, explored, elapsed)
