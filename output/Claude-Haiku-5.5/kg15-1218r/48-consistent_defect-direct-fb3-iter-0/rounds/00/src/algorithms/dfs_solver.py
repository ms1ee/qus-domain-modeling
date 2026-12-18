"""Depth-first search pathfinding with backtracking."""

import time

from algorithms.common import (
    build_result,
    open_neighbors,
    prepare_maze,
    resolve_endpoints,
)


class DFSSolver:
    """Finds a route with an explicit stack and records the visiting trace.

    The returned path is the full visiting trace, including backtracking
    steps, so consecutive coordinates are always adjacent. Its path_length
    is the number of cells on the final route from start to end.
    """

    def solve(self, maze_matrix, start_point, end_point):
        maze = prepare_maze(maze_matrix)
        start, end = resolve_endpoints(maze, start_point, end_point)

        began = time.perf_counter()
        visited = {start}
        stack = [start]
        trace = [start]

        while stack and stack[-1] != end:
            current = stack[-1]
            next_cell = None
            for neighbor in open_neighbors(maze, current):
                if neighbor not in visited:
                    next_cell = neighbor
                    break
            if next_cell is not None:
                visited.add(next_cell)
                stack.append(next_cell)
                trace.append(next_cell)
            else:
                stack.pop()
                if stack:
                    trace.append(stack[-1])

        found = bool(stack) and stack[-1] == end
        route = list(stack) if found else []
        elapsed = time.perf_counter() - began
        return build_result(found, trace, len(visited), len(route), elapsed)
