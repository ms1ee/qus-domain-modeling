"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import make_result, open_neighbors, prepare_search, reconstruct_path


def manhattan(a, b):
    """Manhattan distance between two [row, col] points (admissible and consistent here)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


# Aliases for the heuristic function.
manhattan_distance = manhattan


def heuristic(a, b):
    """Heuristic used by A*: Manhattan distance between two [row, col] points."""
    return manhattan(a, b)


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal shortest path using A* search.

    Priority is f = g + h, with g the actual steps from start and h the
    Manhattan distance to the goal. Ties on f are broken by smaller h.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length, search_time.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    counter = itertools.count()
    h_start = heuristic(start, end)
    heap = [(h_start, h_start, next(counter), start)]
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    explored = 0
    found = False

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        g_cost = g_score[node]
        for neighbor in open_neighbors(maze, node):
            if neighbor in closed:
                continue
            tentative = g_cost + 1
            if tentative < g_score.get(neighbor, float("inf")):
                g_score[neighbor] = tentative
                parent[neighbor] = node
                h_cost = heuristic(neighbor, end)
                heapq.heappush(heap, (tentative + h_cost, h_cost, next(counter), neighbor))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, explored, elapsed)
