"""A* maze solver with Manhattan or Euclidean heuristic."""

import heapq
import math

from algorithms.base_solver import BaseSolver, reconstruct_path
from maze_validator import open_neighbors


def manhattan_distance(a, b):
    """Manhattan distance between two (row, col) cells."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def euclidean_distance(a, b):
    """Euclidean distance between two (row, col) cells."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


HEURISTICS = {
    "manhattan": manhattan_distance,
    "euclidean": euclidean_distance,
}


class AStarSolver(BaseSolver):
    """Finds an optimal path using A* search with an admissible, consistent heuristic."""

    name = "astar"

    def __init__(self, heuristic="manhattan"):
        if heuristic not in HEURISTICS:
            raise ValueError(
                f"unsupported heuristic {heuristic!r}; choose from {sorted(HEURISTICS)}"
            )
        self.heuristic_type = heuristic
        self._heuristic = HEURISTICS[heuristic]

    def _search(self, maze, start, end):
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        initial_h = self._heuristic(start, end)
        heap = [(initial_h, initial_h, 0, start)]
        counter = 0
        explored = 0

        while heap:
            _, _, _, current = heapq.heappop(heap)
            if current in closed:
                continue
            closed.add(current)
            explored += 1
            if current == end:
                return reconstruct_path(parent, end), explored
            for neighbor in open_neighbors(maze, current):
                if neighbor in closed:
                    continue
                tentative = g_score[current] + 1
                if neighbor not in g_score or tentative < g_score[neighbor]:
                    g_score[neighbor] = tentative
                    parent[neighbor] = current
                    counter += 1
                    h_value = self._heuristic(neighbor, end)
                    heapq.heappush(heap, (tentative + h_value, h_value, counter, neighbor))

        return [], explored
