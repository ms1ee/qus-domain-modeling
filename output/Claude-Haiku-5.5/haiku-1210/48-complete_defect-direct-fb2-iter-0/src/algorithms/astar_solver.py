"""A* path finder using a Manhattan-distance heuristic."""
from __future__ import annotations

import heapq
import itertools
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from utils.grid import Coord, make_result, open_neighbors, prepare_search_inputs, reconstruct_path


def manhattan_distance(a: Coord, b: Coord) -> int:
    """Manhattan distance heuristic between two grid coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find an optimal path using A* with a priority queue.

    The priority of a node is ``g + h`` where ``g`` is the true step cost from
    the start and ``h`` is the Manhattan distance to the end. Because the
    heuristic is consistent on a 4-connected unit-cost grid, the first time the
    end is expanded the path is optimal (same length as BFS).

    Returns:
        Dictionary with found_solution, path, explored_nodes_count, path_length
        and search_time.

    Raises:
        TypeError / ValueError: If the inputs are invalid.
    """
    maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
    grid = maze.tolist()

    t0 = time.perf_counter()
    counter = itertools.count()
    g_score: Dict[Coord, float] = {start: 0}
    parents: Dict[Coord, Optional[Coord]] = {start: None}
    closed: Set[Coord] = set()
    h0 = manhattan_distance(start, end)
    heap: List[Tuple[int, int, int, Coord]] = [(h0, h0, next(counter), start)]
    explored = 0
    path: List[Coord] = []

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            path = reconstruct_path(parents, end)
            break
        tentative = g_score[node] + 1
        for nb in open_neighbors(grid, node):
            if nb in closed:
                continue
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parents[nb] = node
                h = manhattan_distance(nb, end)
                heapq.heappush(heap, (int(tentative) + h, h, next(counter), nb))
    elapsed = time.perf_counter() - t0
    return make_result(path, explored, elapsed)
