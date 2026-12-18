"""A* pathfinder with a Manhattan-distance heuristic."""

import heapq
import time

import numpy as np

from algorithms.common import SearchResult, open_neighbors, prepare_search, reconstruct_path


def manhattan_distance(point, target):
    """Manhattan distance heuristic between two [row, col] points."""
    return abs(point[0] - target[0]) + abs(point[1] - target[1])


class AStarSolver:
    """Finds an optimal path using f = g + h with a consistent heuristic."""

    def __init__(self):
        self.visited_matrix = None
        self.priority_queue = []

    def solve(self, maze_matrix, start_point, end_point):
        grid, start, end, blocked = prepare_search(maze_matrix, start_point, end_point)
        if blocked is not None:
            return SearchResult([], 0, 0.0, 0, False, blocked)

        began = time.perf_counter()
        self.visited_matrix = np.zeros(grid.shape, dtype=np.uint8)
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        counter = 0
        h_start = manhattan_distance(start, end)
        # Entries: (f, h, tie-breaker, node). Ties prefer nodes closer to the goal.
        self.priority_queue = [(h_start, h_start, counter, start)]
        explored = 0
        found = False

        while self.priority_queue:
            _, _, _, node = heapq.heappop(self.priority_queue)
            if node in closed:
                continue
            closed.add(node)
            self.visited_matrix[node[0], node[1]] = 1
            explored += 1
            if node == end:
                found = True
                break
            current_g = g_score[node]
            for neighbor in open_neighbors(grid, node[0], node[1]):
                tentative_g = current_g + 1
                if neighbor in closed:
                    continue
                if neighbor not in g_score or tentative_g < g_score[neighbor]:
                    g_score[neighbor] = tentative_g
                    parent[neighbor] = node
                    h_value = manhattan_distance(neighbor, end)
                    counter += 1
                    heapq.heappush(
                        self.priority_queue,
                        (tentative_g + h_value, h_value, counter, neighbor),
                    )

        elapsed = time.perf_counter() - began
        if not found:
            return SearchResult([], explored, elapsed, 0, False, "no path exists between start and end")
        path = reconstruct_path(parent, end)
        return SearchResult(path, explored, elapsed, len(path), True, "")
