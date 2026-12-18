"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import time

from algorithms.common import (
    build_result,
    open_neighbors,
    prepare_maze,
    reconstruct_path,
    resolve_endpoints,
)


class AStarSolver:
    """Finds an optimal path using a priority queue ordered by g + h.

    The Manhattan distance is admissible and consistent on a unit-cost grid,
    so the returned path has the same length as BFS.
    """

    def solve(self, maze_matrix, start_point, end_point):
        maze = prepare_maze(maze_matrix)
        start, end = resolve_endpoints(maze, start_point, end_point)

        def heuristic(cell):
            return abs(cell[0] - end[0]) + abs(cell[1] - end[1])

        began = time.perf_counter()
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        counter = 1
        heap = [(heuristic(start), heuristic(start), 0, start)]
        explored = 0
        found = False

        while heap:
            _, _, _, current = heapq.heappop(heap)
            if current in closed:
                continue
            closed.add(current)
            explored += 1
            if current == end:
                found = True
                break
            for neighbor in open_neighbors(maze, current):
                if neighbor in closed:
                    continue
                tentative = g_score[current] + 1
                if neighbor not in g_score or tentative < g_score[neighbor]:
                    g_score[neighbor] = tentative
                    parent[neighbor] = current
                    h_value = heuristic(neighbor)
                    heapq.heappush(heap, (tentative + h_value, h_value, counter, neighbor))
                    counter += 1

        route = reconstruct_path(parent, end) if found else []
        elapsed = time.perf_counter() - began
        return build_result(found, route, explored, len(route), elapsed)
