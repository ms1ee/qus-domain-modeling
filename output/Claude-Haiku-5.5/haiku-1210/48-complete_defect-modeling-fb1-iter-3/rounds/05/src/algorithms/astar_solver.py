"""A* pathfinder with a pluggable admissible heuristic."""
from __future__ import annotations

import heapq
import itertools
import math
from time import perf_counter
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import (
    Coordinate,
    SearchResult,
    as_maze,
    build_path,
    check_endpoints,
    open_neighbors,
)


def manhattan_distance(a: Coordinate, b: Coordinate) -> float:
    """Manhattan distance between two grid cells."""
    return float(abs(a[0] - b[0]) + abs(a[1] - b[1]))


def euclidean_distance(a: Coordinate, b: Coordinate) -> float:
    """Euclidean distance between two grid cells."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


HEURISTIC_FUNCTIONS: Dict[str, Callable[[Coordinate, Coordinate], float]] = {
    "manhattan": manhattan_distance,
    "euclidean": euclidean_distance,
}


class Heuristic:
    """Named heuristic function used by A*."""

    def __init__(self, name: str = "manhattan") -> None:
        if not isinstance(name, str) or name.lower() not in HEURISTIC_FUNCTIONS:
            raise ValueError(
                f"Unsupported heuristic '{name}'. Choose from {sorted(HEURISTIC_FUNCTIONS)}"
            )
        self.name = name.lower()
        self.function = HEURISTIC_FUNCTIONS[self.name]

    def __call__(self, a: Coordinate, b: Coordinate) -> float:
        return self.function(a, b)


class AStarSolver:
    """Finds an optimal shortest path using A* search.

    Heap entries are ordered by (f, h, insertion counter). Ties on f are
    broken in favour of the smaller heuristic value, i.e. the node deeper
    along the path, which reduces the number of expanded nodes.
    """

    def __init__(self, heuristic: str = "manhattan") -> None:
        self.heuristic = Heuristic(heuristic)
        self.open_set: List[Tuple[float, float, int, Coordinate]] = []
        self.g_scores: Optional[np.ndarray] = None
        self.closed: Optional[np.ndarray] = None
        self.parents: Dict[Coordinate, Optional[Coordinate]] = {}

    def search(self, maze, start_point, end_point) -> SearchResult:
        """Run A* from start_point to end_point."""
        maze = as_maze(maze)
        start, end = check_endpoints(maze, start_point, end_point)

        begin = perf_counter()
        self.g_scores = np.full(maze.shape, np.inf, dtype=float)
        self.closed = np.zeros(maze.shape, dtype=bool)
        self.parents = {start: None}
        self.g_scores[start] = 0.0
        counter = itertools.count()
        start_h = self.heuristic(start, end)
        self.open_set = [(start_h, start_h, next(counter), start)]
        explored = 0
        found = False

        while self.open_set:
            _f, _h, _tie, node = heapq.heappop(self.open_set)
            if self.closed[node]:
                continue
            self.closed[node] = True
            explored += 1
            if node == end:
                found = True
                break
            g = float(self.g_scores[node])
            for nb in open_neighbors(maze, node):
                if self.closed[nb]:
                    continue
                tentative_g = g + 1.0
                if tentative_g < self.g_scores[nb]:
                    self.g_scores[nb] = tentative_g
                    self.parents[nb] = node
                    h = self.heuristic(nb, end)
                    heapq.heappush(
                        self.open_set,
                        (tentative_g + h, h, next(counter), nb),
                    )

        elapsed = perf_counter() - begin
        path = build_path(self.parents, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
