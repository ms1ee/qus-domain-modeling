"""Depth-first search pathfinding with explicit backtracking."""

import time

from algorithms.common import iter_neighbors, prepare_search, to_coordinate_list
from config import PATH_VALUE


def solve_dfs(maze_matrix, start_point, end_point):
    """Search for a path using a stack-based DFS.

    The returned ``path`` is the trace of visited nodes in visiting order.
    Backtracking steps are recorded as well, so consecutive coordinates are
    always adjacent (distance 1). ``solution_path`` holds the final
    start->end path extracted from the stack.

    Returns:
        dict with keys: algorithm, found_solution, path, solution_path,
        explored_nodes_count, path_length, search_time.

    Raises:
        TypeError / ValueError for invalid maze or points.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    shape = maze.shape

    begin = time.perf_counter()
    visited = {start}
    stack = [start]
    trace = [start]
    found = start == end

    while stack and not found:
        current = stack[-1]
        next_cell = None
        for neighbor in iter_neighbors(current[0], current[1], shape):
            if maze[neighbor] == PATH_VALUE and neighbor not in visited:
                next_cell = neighbor
                break
        if next_cell is None:
            stack.pop()
            if stack:
                trace.append(stack[-1])  # record backtracking step
            continue
        visited.add(next_cell)
        stack.append(next_cell)
        trace.append(next_cell)
        if next_cell == end:
            found = True

    elapsed = time.perf_counter() - begin
    solution = list(stack) if found else []

    return {
        "algorithm": "dfs",
        "found_solution": found,
        "path": to_coordinate_list(trace),
        "solution_path": to_coordinate_list(solution),
        "explored_nodes_count": len(visited),
        "path_length": len(solution),
        "search_time": elapsed,
    }
