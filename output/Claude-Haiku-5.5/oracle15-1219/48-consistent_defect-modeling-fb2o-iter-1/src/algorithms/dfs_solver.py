"""Depth-first search pathfinder."""

import time

import numpy as np

from algorithms.common import DIRECTIONS, PathSolver, prepare_search_inputs


class DFSSolver(PathSolver):
    """Find a path with stack-based depth-first search.

    The returned ``path`` is the visiting trace: every move (forward or
    backtrack) is included, so consecutive coordinates are always adjacent.
    ``path_length`` is the number of steps in the final solution path.
    """

    name = "dfs"

    def __init__(self):
        self.visited_matrix = None
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start_point to end_point."""
        try:
            maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self.failure(str(exc))

        began = self.now()
        rows, cols = maze.shape
        self.visited_matrix = np.zeros((rows, cols), dtype=bool)
        self.visited_matrix[start] = True
        self.stack = [start]
        trace = [start]
        explored = 1
        found = start == end

        while self.stack and not found:
            current = self.stack[-1]
            next_node = None
            for d_row, d_col in DIRECTIONS:
                candidate = (current[0] + d_row, current[1] + d_col)
                if (
                    0 <= candidate[0] < rows
                    and 0 <= candidate[1] < cols
                    and maze[candidate] == 0
                    and not self.visited_matrix[candidate]
                ):
                    next_node = candidate
                    break
            if next_node is not None:
                self.visited_matrix[next_node] = True
                self.stack.append(next_node)
                trace.append(next_node)
                explored += 1
                if next_node == end:
                    found = True
            else:
                self.stack.pop()
                if self.stack:
                    trace.append(self.stack[-1])

        elapsed = self.now() - began
        if found:
            return self.build_result(True, trace, explored, elapsed, len(self.stack) - 1)
        return self.build_result(False, trace, explored, elapsed, 0)
