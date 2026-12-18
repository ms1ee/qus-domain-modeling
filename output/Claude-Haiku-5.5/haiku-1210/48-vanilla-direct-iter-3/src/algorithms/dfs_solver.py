"""Depth-first search pathfinding with explicit backtracking."""

import time

from algorithms.common import DIRECTIONS, prepare_search


def dfs_solve(maze_matrix, start_point, end_point):
    """Find a path using a stack-based depth-first search.

    The stack always holds a valid path from start to the current node,
    so the returned path is continuous. Dead ends trigger backtracking
    (pop) and the search tries the remaining directions.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time and algorithm.
    """
    maze, grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    rows, cols = maze.shape

    t0 = time.perf_counter()
    visited = [[False] * cols for _ in range(rows)]
    visited[start[0]][start[1]] = True
    explored = 1
    path_stack = [start]
    dir_stack = [0]
    found = False

    while path_stack:
        r, c = path_stack[-1]
        if (r, c) == end:
            found = True
            break
        advanced = False
        while dir_stack[-1] < len(DIRECTIONS):
            dr, dc = DIRECTIONS[dir_stack[-1]]
            dir_stack[-1] += 1
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] and not visited[nr][nc]:
                visited[nr][nc] = True
                explored += 1
                path_stack.append((nr, nc))
                dir_stack.append(0)
                advanced = True
                break
        if not advanced:
            path_stack.pop()  # backtrack
            dir_stack.pop()

    elapsed = time.perf_counter() - t0
    path = [[r, c] for r, c in path_stack] if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path),
        "search_time": elapsed,
        "algorithm": "dfs",
    }
