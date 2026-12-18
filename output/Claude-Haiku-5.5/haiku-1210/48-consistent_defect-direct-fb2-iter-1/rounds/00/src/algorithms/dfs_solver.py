"""Depth-first search pathfinding."""

import time

from algorithms.common import (
    check_maze_matrix,
    make_result,
    open_neighbors,
    reconstruct_path,
    validate_endpoints,
)


class DFSSolver:
    """Stack-based depth-first search returning a start-to-end route as end-to-start coordinates."""

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path.

        Returns:
            dict with found_solution, path (end -> start list of [row, col]),
            explored_nodes_count, path_length, search_time and visited_order.
        """
        maze = check_maze_matrix(maze_matrix)
        start, end = validate_endpoints(maze, start_point, end_point)

        began = time.perf_counter()
        parents = {start: None}
        visited = set()
        visited_order = []
        stack = [start]
        found = False
        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            visited_order.append([current[0], current[1]])
            if current == end:
                found = True
                break
            for neighbor in open_neighbors(maze, current):
                if neighbor not in visited and neighbor not in parents:
                    parents[neighbor] = current
                    stack.append(neighbor)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, end) if found else []
        return make_result(found, path, len(visited), elapsed, visited_order)
