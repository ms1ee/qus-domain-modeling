"""Depth-first search pathfinder with explicit backtracking."""
import time

import numpy as np

from algorithms.grid_utils import (
    DIRECTIONS,
    build_search_result,
    prepare_search,
)


class DFSSolver:
    """Finds a path with depth-first search.

    Attributes:
        stack: current search path (start to the active node).
        visited_matrix: boolean matrix of visited nodes.
    """

    def __init__(self):
        self.stack = []
        self.visited_matrix = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start_point to end_point.

        Returns:
            dict with found_solution, path (start to end), explored_nodes_count,
            path_length (number of cells on the path), search_time and visit_order.
        """
        passable, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()
        height, width = passable.shape
        visited = np.zeros((height, width), dtype=bool)
        self.visited_matrix = visited

        self.stack = [start]
        next_dir = [0]
        visited[start] = True
        visit_order = [start]
        explored = 1
        found = False

        while self.stack:
            current = self.stack[-1]
            if current == end:
                found = True
                break
            moved = False
            while next_dir[-1] < len(DIRECTIONS):
                dr, dc = DIRECTIONS[next_dir[-1]]
                next_dir[-1] += 1
                nxt = (current[0] + dr, current[1] + dc)
                if (
                    0 <= nxt[0] < height
                    and 0 <= nxt[1] < width
                    and bool(passable[nxt])
                    and not visited[nxt]
                ):
                    visited[nxt] = True
                    self.stack.append(nxt)
                    next_dir.append(0)
                    visit_order.append(nxt)
                    explored += 1
                    moved = True
                    break
            if not moved:
                # Dead end: backtrack.
                self.stack.pop()
                next_dir.pop()

        elapsed = time.perf_counter() - began
        path = list(self.stack) if found else []
        return build_search_result(found, path, explored, elapsed, visit_order)
