"""Shared helper functions for maze generators and search algorithms.

Coordinates are always [row, column] lists of Python ints.
Maze matrices use 1 for walls and 0 for open paths.
"""

from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_point(point, name="point"):
    """Validate a coordinate and return it as a [row, column] list of ints."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a list [row, column] with two integers")
    row, col = point
    for value in (row, col):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise ValueError(
                f"{name} components must be integers, got {type(value).__name__}"
            )
    return [int(row), int(col)]


def check_maze_matrix(maze_matrix):
    """Validate a maze matrix and return it as a uint8 array.

    Raises ValueError with a descriptive message on any problem.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    if not isinstance(maze_matrix, np.ndarray):
        raise ValueError(
            f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"
        )
    if maze_matrix.dtype.kind not in "biuf":
        raise ValueError(
            f"maze matrix must contain numeric values, got dtype {maze_matrix.dtype}"
        )
    if not np.isin(maze_matrix, (0, 1)).all():
        raise ValueError("maze matrix values must be 0 (path) or 1 (wall)")
    return maze_matrix.astype(np.uint8)


def in_bounds(maze, row, col):
    """Return True if (row, col) lies inside the maze matrix."""
    return 0 <= row < maze.shape[0] and 0 <= col < maze.shape[1]


def open_neighbors(maze, row, col):
    """Yield the open 4-connected neighbours of (row, col) as tuples."""
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if in_bounds(maze, n_row, n_col) and maze[n_row, n_col] == 0:
            yield (int(n_row), int(n_col))


def validate_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search.

    Returns (maze_uint8, start_list, end_list) or raises ValueError.
    """
    maze = check_maze_matrix(maze_matrix)
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    for name, point in (("start_point", start), ("end_point", end)):
        if not in_bounds(maze, point[0], point[1]):
            raise ValueError(
                f"{name} {point} is out of bounds for maze shape {maze.shape}"
            )
        if maze[point[0], point[1]] != 0:
            raise ValueError(f"{name} {point} is a wall")
    return maze, start, end


def reconstruct_path(parent, goal):
    """Rebuild a path from a parent map ending at ``goal`` (tuple)."""
    path = []
    node = goal
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent[node]
    path.reverse()
    return path


def make_search_result(path, nodes_explored, search_time):
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(path),
        "path": path,
        "nodes_explored": int(nodes_explored),
        "search_time": float(search_time),
        "path_length": len(path),
    }


def bfs_distances(maze, start):
    """Return a dict mapping reachable cells (tuples) to BFS distance from start."""
    origin = (int(start[0]), int(start[1]))
    distances = {origin: 0}
    queue = deque([origin])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(maze, node[0], node[1]):
            if neighbour not in distances:
                distances[neighbour] = distances[node] + 1
                queue.append(neighbour)
    return distances


def reachable_set(maze, start):
    """Return the set of open cells (tuples) reachable from start."""
    return set(bfs_distances(maze, start).keys())


def farthest_open_cell(maze, start):
    """Return the [row, col] of the open cell farthest (in steps) from start."""
    distances = bfs_distances(maze, start)
    cell, _ = max(distances.items(), key=lambda item: item[1])
    return [int(cell[0]), int(cell[1])]


def count_components(maze):
    """Count the connected regions of open cells in the maze."""
    seen = np.zeros(maze.shape, dtype=bool)
    count = 0
    for row, col in np.argwhere(maze == 0):
        row, col = int(row), int(col)
        if seen[row, col]:
            continue
        count += 1
        seen[row, col] = True
        stack = [(row, col)]
        while stack:
            node = stack.pop()
            for neighbour in open_neighbors(maze, node[0], node[1]):
                if not seen[neighbour]:
                    seen[neighbour] = True
                    stack.append(neighbour)
    return count
