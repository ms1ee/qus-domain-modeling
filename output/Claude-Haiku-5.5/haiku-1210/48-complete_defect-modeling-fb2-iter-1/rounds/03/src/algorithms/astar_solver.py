"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import build_result, open_neighbors, prepare_search, reconstruct_path


def manhattan_distance(node_a, node_b):
    """Return the Manhattan distance between two (row, col) nodes."""
    return abs(node_a[0] - node_b[0]) + abs(node_a[1] - node_b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal shortest path from start to end using A*.

    Uses f = g + h with unit step costs and the admissible, consistent
    Manhattan heuristic, so the returned path is optimal. Returns a dict with
    found_solution, path, explored_nodes_count, search_time and path_length.
    """
    start, end = prepare_search(maze_matrix, start_point, end_point)
    grid = maze_matrix.tolist()

    began = time.perf_counter()
    counter = itertools.count()
    g_cost = {start: 0}
    parents = {start: None}
    closed = set()
    heap = [(manhattan_distance(start, end), 0, next(counter), start)]
    explored = 0
    found = False
    while heap:
        _, g_value, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for neighbor in open_neighbors(grid, node):
            if neighbor in closed:
                continue
            tentative = g_value + 1
            if neighbor not in g_cost or tentative < g_cost[neighbor]:
                g_cost[neighbor] = tentative
                parents[neighbor] = node
                f_value = tentative + manhattan_distance(neighbor, end)
                heapq.heappush(heap, (f_value, tentative, next(counter), neighbor))
    elapsed = time.perf_counter() - began

    nodes = reconstruct_path(parents, end) if found else []
    return build_result(found, nodes, explored, elapsed)
