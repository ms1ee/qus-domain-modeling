"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.base import (
    build_path,
    manhattan_distance,
    open_neighbors,
    prepare_search,
    search_failure,
    search_success,
)


class AStarSolver:
    """Find an optimal shortest path using A* search.

    The priority of a node is f = g + h, where g is the actual cost from the
    start and h is the Manhattan distance to the end. With unit step costs
    and an admissible, consistent heuristic the returned path has the same
    length as BFS while typically exploring far fewer nodes.
    """

    ALGORITHM = "astar"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start_point to end_point.

        Returns:
            dict with algorithm, found_solution, path ([[r, c], ...]),
            explored_nodes_count, path_length (number of nodes),
            search_time (seconds) and error (None or message).
        """
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return search_failure(self.ALGORITHM, str(exc))

        open_mask = maze == 0
        start_node = (start[0], start[1])
        end_node = (end[0], end[1])

        began = time.perf_counter()
        counter = itertools.count()
        g_score = {start_node: 0}
        parent = {start_node: None}
        closed = set()
        heap = []
        h_start = manhattan_distance(start_node, end_node)
        heapq.heappush(heap, (h_start, h_start, next(counter), start_node))
        explored = 0
        found = False

        while heap:
            _f, _h, _tie, node = heapq.heappop(heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end_node:
                found = True
                break
            for neighbour in open_neighbors(open_mask, node[0], node[1]):
                if neighbour in closed:
                    continue
                tentative = g_score[node] + 1
                if tentative < g_score.get(neighbour, float("inf")):
                    g_score[neighbour] = tentative
                    parent[neighbour] = node
                    h_value = manhattan_distance(neighbour, end_node)
                    heapq.heappush(
                        heap,
                        (tentative + h_value, h_value, next(counter), neighbour),
                    )

        elapsed = time.perf_counter() - began
        if not found:
            return search_failure(
                self.ALGORITHM,
                "no path found from start_point to end_point",
                explored,
                elapsed,
            )
        path = build_path(parent, end_node)
        return search_success(self.ALGORITHM, path, explored, elapsed)
