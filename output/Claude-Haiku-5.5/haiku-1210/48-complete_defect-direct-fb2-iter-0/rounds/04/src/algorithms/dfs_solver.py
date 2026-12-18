"""Depth-first search path finder with explicit backtracking."""
from __future__ import annotations

import time
from typing import Any, Dict, Iterator, List, Set

from utils.grid import Coord, make_result, open_neighbors, prepare_search_inputs


def solve_dfs(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find a path using depth-first search with a stack and backtracking.

    Nodes are pushed onto a stack as they are discovered. When a node has no
    unvisited neighbours left it is popped (backtracking). The returned path is
    the contents of the stack when the end point is reached.

    Returns:
        Dictionary with found_solution, path, explored_nodes_count, path_length
        and search_time.

    Raises:
        TypeError / ValueError: If the inputs are invalid.
    """
    maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
    grid = maze.tolist()

    t0 = time.perf_counter()
    visited: Set[Coord] = {start}
    explored = 1
    stack: List[Coord] = [start]
    iterators: List[Iterator[Coord]] = [iter(open_neighbors(grid, start))]
    path: List[Coord] = [start] if start == end else []

    while stack and not path:
        try:
            nxt = next(iterators[-1])
        except StopIteration:
            stack.pop()
            iterators.pop()
            continue
        if nxt in visited:
            continue
        visited.add(nxt)
        explored += 1
        stack.append(nxt)
        iterators.append(iter(open_neighbors(grid, nxt)))
        if nxt == end:
            path = list(stack)
    elapsed = time.perf_counter() - t0
    return make_result(path, explored, elapsed)
