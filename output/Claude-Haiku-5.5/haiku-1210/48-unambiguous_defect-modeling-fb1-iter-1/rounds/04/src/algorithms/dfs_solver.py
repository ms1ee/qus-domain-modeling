"""Depth-first search pathfinder."""

import time

from config import PATH
from algorithms.common import (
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
                if maze[nb] == PATH and nb not in parents:
                    parents[nb] = node
                    stack.append(nb)

        path = reconstruct_path(parents, end) if found else []
        elapsed = time.perf_counter() - begin
        return make_search_result(found, path, explored, elapsed)
