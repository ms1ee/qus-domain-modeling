"""A* pathfinder with admissible heuristics (optimal and efficient)."""

import heapq
import time

from maze_utils import (build_search_result, euclidean, open_neighbors,
                        prepare_search_inputs, reconstruct_path)


def manhattan_distance(a, b):
    """Manhattan distance heuristic (admissible for 4-connected unit steps)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


HEURISTICS = {
    "manhattan": manhattan_distance,
    "euclidean": euclidean,
}


class AStarSolver:
    """Finds an optimal path using A* search with a configurable heuristic."""

    ALGORITHM_NAME = "astar"

    def __init__(self, heuristic="manhattan"):
        if heuristic not in HEURISTICS:
            raise ValueError(
                f"unsupported heuristic '{heuristic}'; choose from {sorted(HEURISTICS)}")
        self.heuristic_name = heuristic
        self.heuristic = HEURISTICS[heuristic]
        self.priority_queue = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path. Returns the standard search result dictionary."""
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        g_score = {start: 0}
        parent = {}
        closed = set()
        counter = 0
        h_start = self.heuristic(start, end)
        self.priority_queue = [(h_start, h_start, counter, start)]
        explored = 0
        found = False

        while self.priority_queue:
            _, _, _, current = heapq.heappop(self.priority_queue)
            if current in closed:
                continue
            closed.add(current)
            explored += 1
            if current == end:
                found = True
                break
            for neighbor in open_neighbors(maze, current[0], current[1]):
                if neighbor in closed:
                    continue
                tentative = g_score[current] + 1
                if neighbor not in g_score or tentative < g_score[neighbor]:
                    g_score[neighbor] = tentative
                    parent[neighbor] = current
                    h_value = self.heuristic(neighbor, end)
                    counter += 1
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_value, h_value, counter, neighbor))

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return build_search_result(found, path, explored, elapsed)
