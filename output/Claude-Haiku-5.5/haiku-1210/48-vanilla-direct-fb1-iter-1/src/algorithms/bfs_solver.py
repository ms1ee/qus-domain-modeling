"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from common import make_result, neighbors, prepare_search, reconstruct_path


class BFSSolver:
    """Queue based breadth-first search guaranteeing the shortest path."""

    name = "bfs"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path from start to end."""
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return make_result(False, [], 0, 0.0, error=str(exc))

        began = time.perf_counter()
        parent = {start: None}
        queue = deque([start])
        explored = 0
        found = False
        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(maze.shape, node):
                if nb not in parent and maze[nb] == 0:
                    parent[nb] = node
                    queue.append(nb)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return make_result(found, path, explored, elapsed)
