"""A* pathfinder with Manhattan-distance heuristic."""

from __future__ import annotations

import heapq
import itertools
import math
import time
from typing import Dict, List, Optional, Set, Tuple

from algorithms.base_solver import (
    Coordinate,
    SearchResult,
    open_neighbors,
    reconstruct_path,
    validate_inputs,
)


def manhattan_distance(node: Coordinate, goal: Coordinate) -> int:
    """Manhattan distance heuristic (admissible for unit-cost 4-neighbour grids)."""
    return abs(node[0] - goal[0]) + abs(node[1] - goal[1])


class AStarSolver:
    """A* search returning an optimal (shortest) path with a consistent heuristic."""

    ALGORITHM_NAME = "A*"
    HEURISTIC_NAME = "manhattan"

    def __init__(self) -> None:
        self.algorithm_name = self.ALGORITHM_NAME
        self.heuristic = self.HEURISTIC_NAME
        # Heap entries: (f_score, -g_score, tie_breaker, node)
        self.priority_queue: List[Tuple[int, int, int, Coordinate]] = []

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for an optimal path from start to end."""
        error, start, end = validate_inputs(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        mask = maze_matrix == 0
        counter = itertools.count()
        g_score: Dict[Coordinate, int] = {start: 0}
        parent: Dict[Coordinate, Optional[Coordinate]] = {start: None}
        closed: Set[Coordinate] = set()
        self.priority_queue = [(manhattan_distance(start, end), 0, next(counter), start)]
        found = False

        began = time.perf_counter()
        while self.priority_queue:
            _, neg_g, _, current = heapq.heappop(self.priority_queue)
            if current in closed:
                continue
            closed.add(current)
            if current == end:
                found = True
                break
            next_g = -neg_g + 1
            for neighbor in open_neighbors(mask, current):
                if neighbor in closed:
                    continue
                if next_g < g_score.get(neighbor, math.inf):
                    g_score[neighbor] = next_g
                    parent[neighbor] = current
                    f_value = next_g + manhattan_distance(neighbor, end)
                    heapq.heappush(
                        self.priority_queue,
                        (f_value, -next_g, next(counter), neighbor),
                    )
        elapsed = time.perf_counter() - began

        if not found:
            return SearchResult(
                nodes_explored=len(closed),
                search_time=elapsed,
                error="No path found between start and end points",
            )
        path = reconstruct_path(parent, end)
        return SearchResult(
            path=[[r, c] for r, c in path],
            nodes_explored=len(closed),
            search_time=elapsed,
            path_length=len(path) - 1,
            found_solution=True,
        )
