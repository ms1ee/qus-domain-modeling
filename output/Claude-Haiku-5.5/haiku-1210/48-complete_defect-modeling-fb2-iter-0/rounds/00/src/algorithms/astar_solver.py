"""A* pathfinding with selectable admissible heuristics."""

from __future__ import annotations

import heapq
import itertools
import math
import time
from typing import Callable, Dict, List, Tuple

import numpy as np

from algorithms.common import (
    OPEN,
    Coord,
    PathResult,
    iter_neighbors,
    prepare_search,
    reconstruct_path,
)

Heuristic = Callable[[Coord, Coord], float]


def manhattan_distance(a: Coord, b: Coord) -> float:
    """Manhattan distance between two grid coordinates."""
    return float(abs(a[0] - b[0]) + abs(a[1] - b[1]))


def euclidean_distance(a: Coord, b: Coord) -> float:
    """Euclidean distance between two grid coordinates."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


HEURISTICS: Dict[str, Heuristic] = {
    "manhattan": manhattan_distance,
    "euclidean": euclidean_distance,
}


class AStarSolver:
    """Finds an optimal path using a priority queue ordered by f = g + h.

    Both supported heuristics are admissible and consistent for unit-cost
    4-neighbour grids, so the returned path is optimal (same length as BFS).

    Attributes:
        priority_queue: the open list (heap of (f, h, tie_breaker, node)).
        heuristic_name: name of the heuristic in use.
        visited_matrix: boolean matrix of expanded (closed) cells.
    """

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic not in HEURISTICS:
            raise ValueError(
                f"Unknown heuristic {heuristic!r}; choose from {sorted(HEURISTICS)}"
            )
        self.heuristic_name = heuristic
        self.priority_queue: List[Tuple[float, float, int, Coord]] = []
        self.visited_matrix = None

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        """Search for an optimal path. Raises ValueError for invalid inputs."""
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        shape = maze.shape
        heuristic = HEURISTICS[self.heuristic_name]

        started = time.perf_counter()
        counter = itertools.count()
        g_score: Dict[Coord, int] = {start: 0}
        parents: Dict[Coord, Coord] = {}
        closed = np.zeros(shape, dtype=bool)

        h_start = heuristic(start, end)
        self.priority_queue = [(h_start, h_start, next(counter), start)]
        explored = 0
        found = False

        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if closed[node]:
                continue
            closed[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in iter_neighbors(shape, node):
                if maze[neighbor] != OPEN or closed[neighbor]:
                    continue
                tentative = g_score[node] + 1
                if neighbor not in g_score or tentative < g_score[neighbor]:
                    g_score[neighbor] = tentative
                    parents[neighbor] = node
                    h_value = heuristic(neighbor, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_value, h_value, next(counter), neighbor),
                    )

        elapsed = time.perf_counter() - started
        self.visited_matrix = closed
        if not found:
            return PathResult([], explored, elapsed, 0, False)
        path = reconstruct_path(parents, start, end)
        return PathResult(path, explored, elapsed, len(path), True)
