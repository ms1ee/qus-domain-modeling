"""Depth-first pathfinding with explicit backtracking."""
import time

import numpy as np

from algorithms.common import SearchResult, prepare_search, open_neighbors
from config import PASSAGE


class DFSSolver:
    """Find a path using a stack-based depth-first search.

    The ``stack`` always holds the current route from start to the node
    being examined; when no unvisited neighbour exists the solver pops
    (backtracks). Performance: low memory, fast for single-path mazes, but
    the path found is not guaranteed to be the shortest.
    """

    algorithm_name = "dfs"

    def __init__(self):
        self.visit_status = None
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start to end.

        Args:
            maze_matrix: 2-D 0/1 maze (1 = wall, 0 = passage).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            SearchResult: path, nodes explored, search time, path length, found flag.
        """
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        visit = np.zeros(grid.shape, dtype=np.uint8)
        self.visit_status = visit
        self.stack = [start]
        visit[start] = 1
        explored = 1
        found = False

        while self.stack:
            top = self.stack[-1]
            if top == end:
                found = True
                break
            next_node = None
            for neighbor in open_neighbors(grid, top):
                if not visit[neighbor]:
                    next_node = neighbor
                    break
            if next_node is None:
                self.stack.pop()  # backtrack from dead end
            else:
                visit[next_node] = 1
                self.stack.append(next_node)
                explored += 1

        elapsed = time.perf_counter() - began
        path = [[node[0], node[1]] for node in self.stack] if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
