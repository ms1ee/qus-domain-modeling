"""A* heuristic path solver producing optimal paths."""

import heapq
import itertools
import math
import time
from typing import Callable, Dict, Tuple

import numpy as np

from algorithms.common import (
    SearchResult,
    build_result,
    iter_open_neighbors,
    prepare_search,
)

Cell = Tuple[int, int]


def manhattan_distance(a: Cell, b: Cell) -> float:
    """Manhattan distance, admissible for 4-connected unit-cost grids."""
    return float(abs(a[0] - b[0]) + abs(a[1] - b[1]))


def euclidean_distance(a: Cell, b: Cell) -> float:
    """Euclidean distance, also admissible on 4-connected unit-cost grids."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


HEURISTICS: Dict[str, Callable[[Cell, Cell], float]] = {
    "manhattan": manhattan_distance,
    "euclidean": euclidean_distance,
}


class AStarSolver:
    """Finds an optimal path with A* using a binary-heap open set."""

    algorithm_name = "astar"

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic not in HEURISTICS:
            raise ValueError(
                f"unknown heuristic {heuristic!r}; choose from {sorted(HEURISTICS)}"
            )
        self.heuristic: str = heuristic
        self.open_set: list = []
        self.visited: np.ndarray = None

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        h_func = HEURISTICS[self.heuristic]
        self.visited = np.zeros(maze.shape, dtype=np.uint8)
        counter = itertools.count()
        g_score = {start: 0}
        parent = {}
        explored = 0
        found = False

        start_h = h_func(start, end)
        self.open_set = [(start_h, start_h, next(counter), 0, start)]

        t0 = time.perf_counter()
        while self.open_set:
            _f, _h, _tie, g, node = heapq.heappop(self.open_set)
            if self.visited[node]:
                continue
            self.visited[node] = 1
            explored += 1
            if node == end:
                found = True
                break
            for nb in iter_open_neighbors(maze, node):
                if self.visited[nb]:
                    continue
                tentative_g = g + 1
                if nb not in g_score or tentative_g < g_score[nb]:
                    g_score[nb] = tentative_g
                    parent[nb] = node
                    h = h_func(nb, end)
                    heapq.heappush(
                        self.open_set,
                        (tentative_g + h, h, next(counter), tentative_g, nb),
                    )
        elapsed = time.perf_counter() - t0
        return build_result(found, parent, start, end, explored, elapsed)
