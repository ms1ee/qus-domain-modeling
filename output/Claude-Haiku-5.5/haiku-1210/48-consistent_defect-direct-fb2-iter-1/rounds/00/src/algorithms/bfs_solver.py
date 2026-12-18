"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms.common import (
    check_maze_matrix,
    make_result,
    open_neighbors,
    reconstruct_path,
    validate_endpoints,
)


class BFSSolver:
    """Queue-based breadth-first search returning the shortest path (end -> start)."""

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path.

        Returns:
            dict with found_solution, path (end -> start list of [row, col]),
            explored_nodes_count, path_length, search_time and visited_order.
        """
        maze = check_maze_matrix(maze_matrix)
        start, end = validate_endpoints(maze, start_point, end_point)

        began = time.perf_counter()
        parents = {start: None}
        queue = deque([start])
        visited_order = []
        found = False
        while queue:
            current = queue.popleft()
            visited_order.append([current[0], current[1]])
            if current == end:
                found = True
                break
            for neighbor in open_neighbors(maze, current):
                if neighbor not in parents:
                    parents[neighbor] = current
                    queue.append(neighbor)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, end) if found else []
        return make_result(found, path, len(visited_order), elapsed, visited_order)
