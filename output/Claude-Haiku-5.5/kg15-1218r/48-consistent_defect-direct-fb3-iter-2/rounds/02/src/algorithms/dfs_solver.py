"""Depth-first search pathfinding with backtracking.

The search uses an explicit stack and backtracks when a branch is exhausted.
The returned path is the simple path in visiting order (start -> end), so the
first element is the start point, the last element is the end point,
consecutive coordinates are adjacent, every coordinate is unique, and
len(path) - 1 equals path_length.
"""

import numpy as np

from config import PATH
from utils.grid_utils import DIRECTIONS


def solve_dfs(maze, start, end):
    """Search for a path from start to end using an explicit stack.

    Returns a dict with:
        found_solution: bool
        path: simple path from start to end (list of (row, col) tuples)
        explored_nodes_count: number of distinct nodes visited during search
        path_length: number of steps in the path (len(path) - 1)
    """
    rows, cols = maze.shape
    visited = np.zeros((rows, cols), dtype=bool)
    visited[start] = True
    stack = [start]
    explored = 1
    found = start == end

    while stack and not found:
        r, c = stack[-1]
        next_node = None
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH and not visited[nr, nc]:
                next_node = (nr, nc)
                break

        if next_node is None:
            # Backtrack: this branch is exhausted.
            stack.pop()
            continue

        visited[next_node] = True
        explored += 1
        stack.append(next_node)
        if next_node == end:
            found = True

    if not found:
        return {"found_solution": False, "path": [], "explored_nodes_count": explored, "path_length": 0}

    path = list(stack)
    return {
        "found_solution": True,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path) - 1,
    }
