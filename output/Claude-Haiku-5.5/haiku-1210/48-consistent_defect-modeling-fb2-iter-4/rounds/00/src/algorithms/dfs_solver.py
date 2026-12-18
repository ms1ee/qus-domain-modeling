"""Depth-first search pathfinder with backtracking trail."""

import time

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    PATH_VALUE,
    build_search_result,
    prepare_maze,
    search_failure,
    validate_endpoints,
)


class DFSSolver:
    """Find a path with an explicit stack.

    Attributes:
        stack: current DFS stack (start node up to the current node).
        visited_matrix: bool matrix of nodes visited.
    """

    ALGORITHM = "dfs"

    def __init__(self):
        self.stack = []
        self.visited_matrix = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start to end.

        Returns:
            dict. ``path`` is the visiting trail (including backtracks, from
            start and ending at end when found). ``solution_path`` is the
            simple start-to-end path.
        """
        try:
            maze = prepare_maze(maze_matrix)
            start, end = validate_endpoints(maze, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return search_failure(self.ALGORITHM, str(exc))

        rows, cols = maze.shape
        began = time.perf_counter()
        self.visited_matrix = np.zeros((rows, cols), dtype=bool)
        self.visited_matrix[start] = True
        self.stack = [start]
        trail = [start]
        explored = 1
        found = False

        while self.stack:
            current = self.stack[-1]
            if current == end:
                found = True
                break
            next_node = None
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = current[0] + d_row, current[1] + d_col
                if (
                    0 <= n_row < rows
                    and 0 <= n_col < cols
                    and maze[n_row, n_col] == PATH_VALUE
                    and not self.visited_matrix[n_row, n_col]
                ):
                    next_node = (n_row, n_col)
                    break
            if next_node is None:
                self.stack.pop()
                if self.stack:
                    trail.append(self.stack[-1])
            else:
                self.visited_matrix[next_node] = True
                explored += 1
                self.stack.append(next_node)
                trail.append(next_node)

        elapsed = time.perf_counter() - began
        solution = list(self.stack) if found else []
        return build_search_result(
            self.ALGORITHM, found, trail, solution, explored, elapsed
        )
