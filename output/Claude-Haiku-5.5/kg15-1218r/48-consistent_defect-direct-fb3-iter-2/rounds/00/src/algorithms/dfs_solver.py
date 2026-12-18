"""Depth-first search pathfinding with backtracking trace."""

import numpy as np

from config import PATH
from utils.grid_utils import DIRECTIONS, reconstruct_path  # noqa: F401 (re-export helper)


def solve_dfs(maze, start, end):
    """Search for a path from start to end using an explicit stack.

    Returns a dict with:
        found_solution: bool
        path: visiting trace (including backtrack steps), end -> start order,
              consecutive entries are always adjacent
        explored_nodes_count: number of distinct nodes visited
        path_length: number of steps in the final simple path
    """
    rows, cols = maze.shape
    visited = np.zeros((rows, cols), dtype=bool)
    visited[start] = True
    stack = [start]
    trace = [start]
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
            stack.pop()
            if stack:
                trace.append(stack[-1])
            continue

        visited[next_node] = True
        explored += 1
        stack.append(next_node)
        trace.append(next_node)
        if next_node == end:
            found = True

    if not found:
        return {"found_solution": False, "path": [], "explored_nodes_count": explored, "path_length": 0}

    return {
        "found_solution": True,
        "path": list(reversed(trace)),
        "explored_nodes_count": explored,
        "path_length": len(stack) - 1,
    }
