"""Depth-first search pathfinding with backtracking."""

import time

import numpy as np

from algorithms.common import open_neighbors, prepare_search, to_coord_list


def solve_dfs(maze_matrix, start_point, end_point):
    """Search for a path with iterative DFS.

    The returned `path` is the complete walk of the search in visiting order:
    every step (including backtracking steps) moves to an adjacent path cell,
    starts at start_point and, when found, ends at end_point.
    `path_length` is the number of cells on the final solution path (the
    current DFS stack when the end is reached).

    Returns a dict with keys: found_solution, path, explored_nodes_count,
    path_length, search_time.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    visited = np.zeros(maze.shape, dtype=bool)
    visited[start] = True
    stack = [start]
    walk = [start]
    found = start == end

    while stack and not found:
        current = stack[-1]
        next_node = None
        for neighbor in open_neighbors(maze, current):
            if not visited[neighbor]:
                next_node = neighbor
                break
        if next_node is None:
            stack.pop()
            if stack:
                walk.append(stack[-1])  # backtrack step to the parent
        else:
            visited[next_node] = True
            stack.append(next_node)
            walk.append(next_node)
            if next_node == end:
                found = True

    elapsed = time.perf_counter() - began
    solution = list(stack) if found else []
    return {
        "found_solution": found,
        "path": to_coord_list(walk),
        "explored_nodes_count": int(visited.sum()),
        "path_length": len(solution),
        "search_time": elapsed,
    }
