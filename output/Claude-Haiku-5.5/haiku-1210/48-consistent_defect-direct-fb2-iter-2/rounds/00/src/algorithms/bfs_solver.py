"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms.common import build_result, iter_neighbors, reconstruct_path


def solve(maze_matrix, start_point, end_point):
    """Find a shortest path using a FIFO queue.

    Args:
        maze_matrix: 2D array, 0 = path, 1 = wall (already validated).
        start_point: (row, col) start coordinates.
        end_point: (row, col) end coordinates.

    Returns:
        dict: found_solution, path (from end to start), explored_nodes_count,
        path_length (number of cells in path), search_time, visited_order.
    """
    start = (int(start_point[0]), int(start_point[1]))
    end = (int(end_point[0]), int(end_point[1]))
    shape = maze_matrix.shape

    t0 = time.perf_counter()
    queue = deque([start])
    parent = {start: None}
    discovered = {start}
    visited_order = []
    found = False

    while queue:
        node = queue.popleft()
        visited_order.append(node)
        if node == end:
            found = True
            break
        for nb in iter_neighbors(node, shape):
            if nb not in discovered and maze_matrix[nb[0], nb[1]] == 0:
                discovered.add(nb)
                parent[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, end) if found else []
    return build_result(found, path, visited_order, len(visited_order), elapsed)


def reachable_cells(maze_matrix, start):
    """Return the set of path cells reachable from ``start`` (4-connectivity).

    Args:
        maze_matrix: 2D array, 0 = path, 1 = wall.
        start: (row, col) starting cell.

    Returns:
        set[tuple[int, int]]: reachable path cells; empty if start is a wall.
    """
    start = (int(start[0]), int(start[1]))
    if maze_matrix[start[0], start[1]] != 0:
        return set()
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in iter_neighbors(node, maze_matrix.shape):
            if nb not in seen and maze_matrix[nb[0], nb[1]] == 0:
                seen.add(nb)
                queue.append(nb)
    return seen
