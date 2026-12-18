"""A* pathfinding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

from algorithms.common import open_neighbors, prepare_search, to_coord_list


def manhattan_distance(a, b):
    """Manhattan distance between two [row, col] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal path with A*.

    The Manhattan heuristic is admissible and consistent on a 4-connected grid,
    so the returned path has the same length as BFS.
    `explored_nodes_count` counts nodes expanded (moved to the closed set).

    Returns a dict with keys: found_solution, path (start -> end), explored_nodes_count,
    path_length (number of cells on the path), search_time.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    h_start = manhattan_distance(start, end)
    heap = [(h_start, h_start, next(counter), start)]
    found = False

    while heap:
        _, _, _, current = heapq.heappop(heap)
        if current in closed:
            continue
        closed.add(current)
        if current == end:
            found = True
            break
        for neighbor in open_neighbors(maze, current):
            if neighbor in closed:
                continue
            tentative_g = g_score[current] + 1
            if neighbor not in g_score or tentative_g < g_score[neighbor]:
                g_score[neighbor] = tentative_g
                parent[neighbor] = current
                h_value = manhattan_distance(neighbor, end)
                heapq.heappush(
                    heap, (tentative_g + h_value, h_value, next(counter), neighbor)
                )

    path = []
    if found:
        node = end
        while node is not None:
            path.append(node)
            node = parent[node]
        path.reverse()

    elapsed = time.perf_counter() - began
    return {
        "found_solution": found,
        "path": to_coord_list(path),
        "explored_nodes_count": len(closed),
        "path_length": len(path),
        "search_time": elapsed,
    }
