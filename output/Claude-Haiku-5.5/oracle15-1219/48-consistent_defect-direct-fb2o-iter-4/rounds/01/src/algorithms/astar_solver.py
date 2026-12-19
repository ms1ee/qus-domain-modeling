"""A* path finding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import (
    iter_open_neighbors,
    prepare_search,
    reconstruct_path,
    to_coordinate_list,
)


def manhattan_distance(a, b):
    """Manhattan distance between two (row, col) coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def astar_solve(maze_matrix, start_point, end_point):
    """Find an optimal path from start to end using A*.

    The priority queue is ordered by f = g + h, with h the Manhattan distance to
    the end point (admissible and consistent on a 4-connected unit-cost grid),
    so the returned path has the same length as BFS.

    Returns a dict with: found_solution, path (start to end, [] if none),
    explored_nodes_count, path_length (number of cells), search_time (seconds),
    and visited_order.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    g_score = {start: 0}
    parent = {start: None}
    counter = itertools.count()
    heap = [(manhattan_distance(start, end), manhattan_distance(start, end), next(counter), start)]
    closed = set()
    order = []
    found = False

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        order.append(node)
        if node == end:
            found = True
            break
        for neighbor in iter_open_neighbors(maze, node[0], node[1]):
            if neighbor in closed:
                continue
            tentative = g_score[node] + 1
            if neighbor not in g_score or tentative < g_score[neighbor]:
                g_score[neighbor] = tentative
                parent[neighbor] = node
                h_value = manhattan_distance(neighbor, end)
                heapq.heappush(heap, (tentative + h_value, h_value, next(counter), neighbor))

    elapsed = time.perf_counter() - began
    path = to_coordinate_list(reconstruct_path(parent, end)) if found else []

    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": len(order),
        "path_length": len(path),
        "search_time": elapsed,
        "visited_order": to_coordinate_list(order),
    }
