"""Depth-first pathfinding with explicit backtracking."""

import time

from algorithms.common import make_search_result, open_neighbors, prepare_search


def solve_dfs(maze_matrix, start_point, end_point):
    """Search for a path with depth-first search.

    The current DFS branch is kept on a stack; when a node has no unvisited
    neighbours the search backtracks by popping it. When the end is reached
    the stack itself is the path.

    Returns:
        dict with ``found_solution``, ``path`` (list of [row, col]),
        ``explored_nodes_count``, ``path_length`` and ``search_time``.

    Raises:
        ValueError: for invalid maze or endpoint inputs.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    visited = maze.shape[0] * [None]
    visited = [[False] * maze.shape[1] for _ in range(maze.shape[0])]
    stack = [start]
    visited[start[0]][start[1]] = True
    explored = 1
    found = False

    while stack:
        cur = stack[-1]
        if cur == end:
            found = True
            break
        next_cell = None
        for nr, nc in open_neighbors(maze, cur[0], cur[1]):
            if not visited[nr][nc]:
                next_cell = (nr, nc)
                break
        if next_cell is None:
            stack.pop()  # backtrack
            continue
        visited[next_cell[0]][next_cell[1]] = True
        explored += 1
        stack.append(next_cell)

    elapsed = time.perf_counter() - began
    path = [[int(r), int(c)] for r, c in stack] if found else []
    return make_search_result(found, path, explored, elapsed)
