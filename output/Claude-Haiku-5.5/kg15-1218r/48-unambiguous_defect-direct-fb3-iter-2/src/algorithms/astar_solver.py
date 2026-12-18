"""A* pathfinding with a Manhattan distance heuristic.

The Manhattan heuristic is consistent for unit-cost 4-connected grids, so the
first time the goal is expanded the path is optimal (same length as BFS).
"""
from __future__ import annotations

import heapq
import itertools
import time
from typing import Any, Dict, List

from utils.grid import build_path, open_neighbors, prepare_search


def solve_astar(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find an optimal path with A* search.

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

    def heuristic(node):
        return abs(node[0] - end_node[0]) + abs(node[1] - end_node[1])

    began = time.perf_counter()
    counter = itertools.count()
    h_start = heuristic(start_node)
    heap = [(h_start, h_start, next(counter), start_node)]
    g_score = {start_node: 0}
    parent = {start_node: None}
    closed = set()
    explored = 0
    found = False

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end_node:
            found = True
            break
        tentative = g_score[node] + 1
        for neighbour in open_neighbors(maze, node):
            if neighbour in closed:
                continue
            if neighbour not in g_score or tentative < g_score[neighbour]:
                g_score[neighbour] = tentative
                parent[neighbour] = node
                h_value = heuristic(neighbour)
                heapq.heappush(
                    heap, (tentative + h_value, h_value, next(counter), neighbour)
                )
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
