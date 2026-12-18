"""Depth-first search pathfinder."""

import os
import sys
import time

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


class DFSSolver:
    """Finds a path with an explicit-stack depth-first search.

    Low memory use and fast for single-path scenarios; the returned path is
    valid but not necessarily the shortest.
    """

    algorithm_name = "dfs"

    def __init__(self):
        self.memory = []

    def solve(self, maze_matrix, start_point, end_point) -> dict:
        """Search for a path from start_point to end_point.

        Returns:
            Dict with found_solution, path, explored_nodes_count,
            path_length and search_time.
        """
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        rows, cols = maze.shape
        grid = maze.tolist()
        begin = time.perf_counter()

        parents = {start: None}
        stack = [start]
        self.memory = stack
        explored = 0
        found = False
        while stack:
            node = stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(node, rows, cols):
                if grid[nb[0]][nb[1]] == PATH and nb not in parents:
                    parents[nb] = node
                    stack.append(nb)

        path = reconstruct_path(parents, end) if found else []
        elapsed = time.perf_counter() - begin
        return make_search_result(found, path, explored, elapsed)
