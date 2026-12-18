"""Depth-first search path finding with backtracking."""

import time
from typing import Any, Dict

from algorithms.common import build_result, neighbors_of, prepare_search


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find a path with an explicit-stack DFS.

    The returned path is the walk in visiting order from start to end; it
    includes backtracking steps so that consecutive coordinates are always
    at distance 1. path_length is the length of the final simple path.
    """
    grid, rows, cols, start, end = prepare_search(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    visited = {start}
    walk = [start]
    path_stack = [start]
    found = start == end

    while path_stack and not found:
        cur = path_stack[-1]
        nxt = None
        for nb in neighbors_of(cur, grid, rows, cols):
            if nb not in visited:
                nxt = nb
                break
        if nxt is not None:
            visited.add(nxt)
            path_stack.append(nxt)
            walk.append(nxt)
            if nxt == end:
                found = True
        else:
            path_stack.pop()
            if path_stack:
                walk.append(path_stack[-1])  # backtrack step
    elapsed = time.perf_counter() - began

    if found:
        return build_result("dfs", True, walk, len(visited), len(path_stack) - 1, elapsed)
    return build_result("dfs", False, [], len(visited), 0, elapsed)
