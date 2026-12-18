"""A* pathfinder with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.common import (
    build_search_result,
    open_neighbors,
    prepare_maze,
    reconstruct_path,
    search_failure,
    validate_endpoints,
)


def manhattan(a, b):
    """Manhattan distance between two (row, col) nodes."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver:
    """Find an optimal path with A* using a priority queue.

    Attributes:
        open_set: heap of (f, g, tie_breaker, node) entries.
        heuristic: name of the heuristic in use ("manhattan").
        visited_matrix: bool matrix of closed (expanded) nodes.
    """

    ALGORITHM = "astar"
    HEURISTIC = "manhattan"

    def __init__(self):
        self.open_set = []
        self.heuristic = self.HEURISTIC
        self.visited_matrix = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start to end.

        ``nodes_explored`` counts nodes expanded (closed) before the goal.
        """
        try:
            maze = prepare_maze(maze_matrix)
            start, end = validate_endpoints(maze, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return search_failure(self.ALGORITHM, str(exc))

        began = time.perf_counter()
        self.visited_matrix = np.zeros(maze.shape, dtype=bool)
        counter = itertools.count()
        self.open_set = [(manhattan(start, end), 0, next(counter), start)]
        g_score = {start: 0}
        parents = {start: None}
        closed = set()
        found = False

        while self.open_set:
            _, g_cost, _, current = heapq.heappop(self.open_set)
            if current in closed:
                continue
            closed.add(current)
            self.visited_matrix[current] = True
            if current == end:
                found = True
                break
            for neighbor in open_neighbors(maze, current):
                tentative = g_score[current] + 1
                if neighbor not in g_score or tentative < g_score[neighbor]:
                    g_score[neighbor] = tentative
                    parents[neighbor] = current
                    heapq.heappush(
                        self.open_set,
                        (
                            tentative + manhattan(neighbor, end),
                            tentative,
                            next(counter),
                            neighbor,
                        ),
                    )

        elapsed = time.perf_counter() - began
        solution = reconstruct_path(parents, end) if found else []
        return build_search_result(
            self.ALGORITHM, found, solution, solution, len(closed), elapsed
        )
