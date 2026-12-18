"""BFS pathfinding using a FIFO queue (guarantees the shortest path)."""
from __future__ import annotations

import time
from collections import deque
from typing import Any, Dict, List

from utils.grid import build_path, open_neighbors, prepare_search


def solve_bfs(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find a shortest path with breadth-first search.

    Returns:
        dict with keys: found_solution (bool), path (list of [row, col]),
        explored_nodes_count (int), path_length (int, number of steps),
        search_time (float seconds).

    Raises:
        ValueError / TypeError for invalid inputs.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    start_node = (start[0], start[1])
    end_node = (end[0], end[1])

    began = time.perf_counter()
    queue = deque([start_node])
    parent = {start_node: None}
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end_node:
            found = True
            break
        for neighbour in open_neighbors(maze, node):
            if neighbour not in parent:
                parent[neighbour] = node
                queue.append(neighbour)
    elapsed = time.perf_counter() - began

    path: List[List[int]] = []
    if found:
        path = build_path(parent, end_node)
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path) - 1 if found else 0,
        "search_time": elapsed,
    }
