"""Depth-first search pathfinding using an explicit stack."""

from time import perf_counter

from algorithms.common import build_result, neighbors4, prepare_inputs, reconstruct_path


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with DFS.

    Returns dict with found_solution, path ([row, col] list), explored_nodes_count,
    path_length (number of steps) and search_time (seconds).
    Raises ValueError for invalid inputs.
    """
    maze, start, end = prepare_inputs(maze_matrix, start_point, end_point)
    began = perf_counter()

    stack = [start]
    parent = {start: None}  # also serves as the "seen" set
    visited = set()
    explored = 0
    found = False

    while stack:
        node = stack.pop()
        if node in visited:
            continue
        visited.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in neighbors4(maze, node[0], node[1]):
            if nb not in parent:
                parent[nb] = node
                stack.append(nb)

    nodes = reconstruct_path(parent, end) if found else []
    return build_result(found, nodes, explored, perf_counter() - began)
