"""A* pathfinder with Manhattan or Euclidean heuristic."""

import heapq
import itertools
import math
import time

from algorithms.common import (
    make_search_result,
    open_neighbors,
    reconstruct_path,
    validate_search_inputs,
)


class AStarSolver:
    """Heuristic search returning an optimal path with fewer expansions than BFS.

    Attributes:
        heuristic_name: "manhattan" or "euclidean".
        priority_queue: heap of (f, h, counter, node) tuples.
    """

    HEURISTICS = ("manhattan", "euclidean")

    def __init__(self, heuristic="manhattan"):
        if heuristic not in self.HEURISTICS:
            raise ValueError(
                f"unsupported heuristic {heuristic!r}; choose from {self.HEURISTICS}"
            )
        self.heuristic_name = heuristic
        self.priority_queue = []

    def _heuristic(self, node, goal):
        d_row = abs(node[0] - goal[0])
        d_col = abs(node[1] - goal[1])
        if self.heuristic_name == "euclidean":
            return math.hypot(d_row, d_col)
        return float(d_row + d_col)

    def solve(self, maze_matrix, start_point, end_point):
        """Search from start to end.

        Returns dict with found_solution, path, nodes_explored, search_time, path_length.
        Raises ValueError for invalid inputs.
        """
        maze, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        began = time.perf_counter()
        begin_node = (start[0], start[1])
        goal = (end[0], end[1])
        g_score = {begin_node: 0}
        parent = {begin_node: None}
        closed = set()
        counter = itertools.count()
        h_start = self._heuristic(begin_node, goal)
        self.priority_queue = [(h_start, h_start, next(counter), begin_node)]
        explored = 0
        found = False

        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == goal:
                found = True
                break
            for neighbour in open_neighbors(maze, node[0], node[1]):
                if neighbour in closed:
                    continue
                tentative = g_score[node] + 1
                if tentative < g_score.get(neighbour, math.inf):
                    g_score[neighbour] = tentative
                    parent[neighbour] = node
                    h_val = self._heuristic(neighbour, goal)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_val, h_val, next(counter), neighbour),
                    )

        path = reconstruct_path(parent, goal) if found else []
        return make_search_result(path, explored, time.perf_counter() - began)
