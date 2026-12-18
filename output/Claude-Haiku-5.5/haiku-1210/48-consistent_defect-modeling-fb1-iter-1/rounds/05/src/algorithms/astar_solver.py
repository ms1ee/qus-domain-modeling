"""A* pathfinder with a Manhattan-distance heuristic."""

from __future__ import annotations

import heapq
from time import perf_counter
from typing import Dict, List, Optional, Set

from algorithms.grid_utils import (
    Coord,
    SearchResult,
    build_search_result,
    check_endpoints,
    normalize_point,
    open_neighbors,
    validate_maze_matrix,
)


def manhattan_distance(a: Coord, b: Coord) -> int:
    """Admissible and consistent heuristic for unit-cost 4-connected grids."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Finds an optimal path using priority-queue based heuristic search.

    ``explored_nodes_count`` is the number of nodes closed (expanded).
    """

    def __init__(self, start_point, end_point) -> None:
        self.start_point: Coord = normalize_point(start_point, "start_point")
        self.end_point: Coord = normalize_point(end_point, "end_point")

    def solve(self, maze_matrix) -> SearchResult:
        maze = validate_maze_matrix(maze_matrix)
        start, end = self.start_point, self.end_point
        check_endpoints(maze, start, end)

        began = perf_counter()
        g_score: Dict[Coord, int] = {start: 0}
        parents: Dict[Coord, Optional[Coord]] = {start: None}
        closed: Set[Coord] = set()
        closed_order: List[Coord] = []
        h_start = manhattan_distance(start, end)
        # Heap entries: (f, h, tie-breaker, node). Lower h breaks ties (deeper nodes).
        heap = [(h_start, h_start, 0, start)]
        counter = 1
        found = False

        while heap:
            _, _, _, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            closed_order.append(node)
            if node == end:
                found = True
                break
            g_node = g_score[node]
            for neighbour in open_neighbors(maze, node):
                if neighbour in closed:
                    continue
                tentative = g_node + 1
                if neighbour not in g_score or tentative < g_score[neighbour]:
                    g_score[neighbour] = tentative
                    parents[neighbour] = node
                    h_value = manhattan_distance(neighbour, end)
                    heapq.heappush(heap, (tentative + h_value, h_value, counter, neighbour))
                    counter += 1

        elapsed = perf_counter() - began
        return build_search_result(found, parents, end, closed_order, elapsed)
