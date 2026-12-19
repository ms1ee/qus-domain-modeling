"""A* pathfinding with a Manhattan distance heuristic."""
from __future__ import annotations

import heapq
import itertools
import time
from typing import Any, Dict, Optional, Tuple

from algorithms.common import (
    build_search_result,
    open_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)

ALGORITHM_NAME = "astar"
Cell = Tuple[int, int]


def manhattan(a: Cell, b: Cell) -> int:
    """Return the Manhattan distance between two grid cells.

    On a 4-connected grid with unit step cost this heuristic is admissible and
    consistent, so A* returns an optimal path.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find an optimal path using A* with a priority queue.

    Ties in f-cost are broken in favour of smaller heuristic values, which
    reduces the number of expanded nodes.

    Args:
        maze_matrix: Maze matrix (0 = path, 1 = wall).
        start_point: [row, column] start coordinate.
        end_point: [row, column] end coordinate.

    Returns:
        Result dictionary with found_solution, path (optimal), explored_nodes_count,
        path_length, search_time and error.

    Raises:
        TypeError, ValueError: If the inputs are invalid.
    """
    open_grid, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    counter = itertools.count()
    g_score: Dict[Cell, int] = {start: 0}
    parent: Dict[Cell, Optional[Cell]] = {start: None}
    start_h = manhattan(start, end)
    heap = [(start_h, start_h, next(counter), start)]
    closed = set()
    explored = 0
    found = False

    while heap:
        _f, _h, _tie, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        tentative_g = g_score[node] + 1
        for neighbor in open_neighbors(open_grid, node):
            if neighbor in closed:
                continue
            if tentative_g < g_score.get(neighbor, float("inf")):
                g_score[neighbor] = tentative_g
                parent[neighbor] = node
                h = manhattan(neighbor, end)
                heapq.heappush(heap, (tentative_g + h, h, next(counter), neighbor))
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return build_search_result(ALGORITHM_NAME, found, path, explored, elapsed)
