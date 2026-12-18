"""Breadth-first search pathfinding (guaranteed shortest path)."""

import time
from collections import deque

from algorithms.common import open_neighbors, prepare_search, to_coord_list


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with BFS using a queue.

    `explored_nodes_count` counts nodes dequeued (expanded) during the search.
    Returns a dict with keys: found_solution, path (start -> end), explored_nodes_count,
    path_length (number of cells on the path), search_time.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    parent = {start: None}
    queue = deque([start])
    explored = 0
    found = False
    while queue:
        current = queue.popleft()
        explored += 1
        if current == end:
            found = True
            break
        for neighbor in open_neighbors(maze, current):
            if neighbor not in parent:
                parent[neighbor] = current
                queue.append(neighbor)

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
        "explored_nodes_count": explored,
        "path_length": len(path),
        "search_time": elapsed,
    }
