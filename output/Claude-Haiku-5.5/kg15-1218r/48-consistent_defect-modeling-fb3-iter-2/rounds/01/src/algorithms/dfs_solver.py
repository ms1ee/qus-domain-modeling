"""Depth-first search solver with explicit backtracking."""

import numpy as np

from algorithms.grid_utils import build_result, open_neighbors, timer


class DFSSolver:
    """Stack-based depth-first search.

    The returned ``path`` is the visiting trail in visiting order, starting at
    the start point and ending at the end point. It includes backtrack steps,
    so consecutive entries are always adjacent cells (distance 1) and every
    entry is a path cell. ``visit_order`` holds the same trail.

    Attributes:
        stack (list): current DFS path (start to current node).
        visited (numpy.ndarray): boolean visit map.
    """

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        maze = maze_matrix
        start = (int(start_point[0]), int(start_point[1]))
        end = (int(end_point[0]), int(end_point[1]))
        t0 = timer()

        self.visited = np.zeros(maze.shape, dtype=bool)
        self.stack = [start]
        self.visited[start] = True
        visit_order = [start]
        explored = 1
        found = start == end

        while self.stack and not found:
            current = self.stack[-1]
            next_cell = None
            for neighbour in open_neighbors(maze, current[0], current[1]):
                if not self.visited[neighbour]:
                    next_cell = neighbour
                    break
            if next_cell is None:
                self.stack.pop()
                if self.stack:
                    visit_order.append(self.stack[-1])
                continue
            self.visited[next_cell] = True
            explored += 1
            self.stack.append(next_cell)
            visit_order.append(next_cell)
            found = next_cell == end

        elapsed = timer() - t0
        path = list(visit_order) if found else []
        return build_result(path, explored, elapsed, visit_order)
