"""Breadth-first search pathfinder (shortest path on unweighted grids)."""

import os
import sys
import time
from collections import deque

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config import PATH  # noqa: E402
from algorithms.common import (  # noqa: E402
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
        grid = maze.tolist()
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
                if grid[nb[0]][nb[1]] == PATH and nb not in parents:
                    parents[nb] = node
                    queue.append(nb)

        path = reconstruct_path(parents, end) if found else []
        elapsed = time.perf_counter() - begin
        return make_search_result(found, path, explored, elapsed)
