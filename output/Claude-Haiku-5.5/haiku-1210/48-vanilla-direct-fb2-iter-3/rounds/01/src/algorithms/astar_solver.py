"""A* search for optimal paths using a Manhattan heuristic."""

import heapq
import itertools
import time

from algorithms.common import check_search_inputs, make_result, manhattan, open_neighbors, reconstruct_path


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A* (unit step costs, Manhattan heuristic).

    ``explored_nodes_count`` counts nodes expanded from the open set.
    """
    start, end = check_search_inputs(maze_matrix, start_point, end_point)
    maze = maze_matrix

    started = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    heap = [(manhattan(start, end), 0, next(counter), start)]
    explored = 0
    found = False

    while heap:
        _, g_cost, _, current = heapq.heappop(heap)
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
            tentative = g_cost + 1
            if neighbor not in g_score or tentative < g_score[neighbor]:
                g_score[neighbor] = tentative
                parent[neighbor] = current
                f_cost = tentative + manhattan(neighbor, end)
                heapq.heappush(heap, (f_cost, tentative, next(counter), neighbor))

    path = reconstruct_path(parent, end) if found else []
    elapsed = time.perf_counter() - started
    return make_result("astar", found, path, explored, elapsed)
