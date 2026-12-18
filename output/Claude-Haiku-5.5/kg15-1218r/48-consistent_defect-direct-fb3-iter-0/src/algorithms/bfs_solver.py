"""Breadth-first search pathfinding (guaranteed shortest path)."""

import time
from collections import deque

from algorithms.common import (
    build_result,
    open_neighbors,
    prepare_maze,
    reconstruct_path,
    resolve_endpoints,
)


class BFSSolver:
    """Finds the shortest path using a FIFO queue."""

    def solve(self, maze_matrix, start_point, end_point):
        maze = prepare_maze(maze_matrix)
        start, end = resolve_endpoints(maze, start_point, end_point)

        began = time.perf_counter()
        parent = {start: None}
        queue = deque([start])
        explored = 0
        found = False

        while queue:
            current = queue.popleft()
            explored += 1
            if current == end:
                found = True
                break
            for neighbor in open_neighbors(maze, current):
                if neighbor not in parent:
                    parent[neighbor] = current
                    queue.append(neighbor)

        route = reconstruct_path(parent, end) if found else []
        elapsed = time.perf_counter() - began
        return build_result(found, route, explored, len(route), elapsed)
