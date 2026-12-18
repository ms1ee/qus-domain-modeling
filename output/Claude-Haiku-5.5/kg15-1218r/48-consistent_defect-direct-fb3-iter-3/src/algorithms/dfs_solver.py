"""Depth-first search pathfinder with explicit backtracking."""

import time

from .common import open_mask, open_neighbors, path_to_list, to_point


def solve_dfs(maze_matrix, start_point, end_point):
    """Search for a route from start to end using depth-first search.

    The returned path is the sequence of visited positions in visiting order,
    including the backtracking steps, so consecutive coordinates are always
    adjacent. path_length is the number of steps in the final route.

    Returns:
        dict with found_solution, path, explored_nodes_count (visited nodes),
        path_length and search_time (seconds).
    """
    began = time.perf_counter()
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    grid = open_mask(maze_matrix)
    rows = len(grid)
    cols = len(grid[0])

    visited = [[False] * cols for _ in range(rows)]
    visited[start[0]][start[1]] = True
    explored = 1
    route = [start]   # current DFS stack (route from start to current node)
    walk = [start]    # all positions in visiting order, including backtracks
    found = start == end

    while route and not found:
        node = route[-1]
        next_node = None
        for nb in open_neighbors(grid, node):
            if not visited[nb[0]][nb[1]]:
                next_node = nb
                break
        if next_node is None:
            # Dead end: backtrack one step.
            route.pop()
            if route:
                walk.append(route[-1])
            continue
        visited[next_node[0]][next_node[1]] = True
        explored += 1
        route.append(next_node)
        walk.append(next_node)
        if next_node == end:
            found = True

    elapsed = time.perf_counter() - began
    if found:
        return {
            "found_solution": True,
            "path": path_to_list(walk),
            "explored_nodes_count": explored,
            "path_length": len(route) - 1,
            "search_time": elapsed,
        }
    return {
        "found_solution": False,
        "path": [],
        "explored_nodes_count": explored,
        "path_length": 0,
        "search_time": elapsed,
    }
