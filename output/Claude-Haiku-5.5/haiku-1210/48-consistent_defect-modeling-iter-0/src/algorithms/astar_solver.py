"""A* pathfinding with Manhattan or Euclidean heuristics."""

import heapq
import itertools
import math
import time

from algorithms.common import (
    PathResult,
    check_maze_matrix,
    check_open,
    open_neighbors,
    parse_point,
    reconstruct_path,
)


def manhattan_distance(a, b):
    """Manhattan (L1) distance between two cells."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def euclidean_distance(a, b):
    """Euclidean (L2) distance between two cells."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


HEURISTICS = {
    "manhattan": manhattan_distance,
    "euclidean": euclidean_distance,
}


class AStarSolver:
    """Best-first search ordered by f = g + h, guaranteeing an optimal path.

    Both supplied heuristics are admissible and consistent for unit-cost
    4-neighbour grids, so the closed-set strategy returns optimal paths.
    """

    name = "astar"

    def __init__(self, heuristic="manhattan"):
        key = str(heuristic).lower()
        if key not in HEURISTICS:
            raise ValueError(
                "Unsupported heuristic %r; choose from %s" % (heuristic, sorted(HEURISTICS))
            )
        self.heuristic = key
        self._heuristic_fn = HEURISTICS[key]

    def solve(self, maze_matrix, start_point, end_point):
        check_maze_matrix(maze_matrix)
        shape = maze_matrix.shape
        start = parse_point(start_point, "start_point", shape)
        end = parse_point(end_point, "end_point", shape)
        check_open(maze_matrix, start, "start_point")
        check_open(maze_matrix, end, "end_point")

        began = time.perf_counter()
        counter = itertools.count()
        g_score = {start: 0}
        parents = {start: None}
        closed = set()
        open_heap = [(self._heuristic_fn(start, end), 0, next(counter), start)]
        visited_order = []
        found = False
        while open_heap:
            _, _, _, node = heapq.heappop(open_heap)
            if node in closed:
                continue
            closed.add(node)
            visited_order.append([node[0], node[1]])
            if node == end:
                found = True
                break
            g_here = g_score[node]
            for neighbour in open_neighbors(maze_matrix, node):
                if neighbour in closed:
                    continue
                tentative = g_here + 1
                if tentative < g_score.get(neighbour, float("inf")):
                    g_score[neighbour] = tentative
                    parents[neighbour] = node
                    priority = tentative + self._heuristic_fn(neighbour, end)
                    heapq.heappush(open_heap, (priority, -tentative, next(counter), neighbour))
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parents, start, end) if found else []
        return PathResult(
            path=path,
            nodes_explored=len(visited_order),
            search_time=elapsed,
            path_length=len(path),
            found=found,
            visited_order=visited_order,
        )
