"""Breadth-first search pathfinder (shortest path on unweighted grids)."""

import time
from collections import deque

from config import PATH
from algorithms.common import (
    make_search_result,
    neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Finds a shortest path using a FIFO queue."""

    algorithm_name = "bfs"

    def __init__(self):
        self.memory = []

    def solve(self, maze_matrix, start_point, end_point) -> dict:
        """Search for a shortest path from start_point to end_point.

        Returns:
            Dict with found_solution, path, explored_nodes_count,
            path_length and search_time.
        """
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        rows, cols = maze.shape
        begin = time.perf_counter()

        parents = {start: None}
        queue = deque([start])
        self.memory = queue
        explored = 0
        found = False
        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(node, rows, cols):
                if maze[nb] == PATH and nb not in parents:
                    parents[nb] = node
                    queue.append(nb)

        path = reconstruct_path(parents, end) if found else []
        elapsed = time.perf_counter() - begin
        return make_search_result(found, path, explored, elapsed)
