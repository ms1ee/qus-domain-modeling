"""Depth-first pathfinding with explicit stack and backtracking."""

import time

import numpy as np

from algorithms.grid_utils import DIRECTIONS
from algorithms.search_result import SearchResult


class DFSSolver:
    """Finds a path by depth-first search.

    The stack holds the current path. When no unvisited neighbour exists the
    top node is popped (backtracking). The path returned is the stack contents
    at the moment the end point is reached.

    Attributes:
        stack: current DFS stack, which is also the current path.
        visited: boolean matrix of visited cells.
    """

    def __init__(self):
        self.stack = []
        self.visited = None

    def search(self, maze, start, end):
        """Search from start to end.

        Args:
            maze: 2-D numpy array (0 open, 1 wall).
            start: (row, col) tuple of an open cell.
            end: (row, col) tuple of an open cell.

        Returns:
            SearchResult; nodes_explored counts cells marked visited.
        """
        began = time.perf_counter()
        rows, cols = maze.shape
        grid = maze.tolist()
        self.visited = np.zeros((rows, cols), dtype=bool)
        self.stack = [start]
        self.visited[start] = True
        explored = 1
        found = start == end

        while self.stack and not found:
            row, col = self.stack[-1]
            next_cell = None
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if (
                    0 <= n_row < rows
                    and 0 <= n_col < cols
                    and grid[n_row][n_col] == 0
                    and not self.visited[n_row, n_col]
                ):
                    next_cell = (n_row, n_col)
                    break
            if next_cell is None:
                self.stack.pop()  # backtrack
                continue
            self.visited[next_cell] = True
            explored += 1
            self.stack.append(next_cell)
            if next_cell == end:
                found = True

        path = list(self.stack) if found else []
        elapsed = time.perf_counter() - began
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
