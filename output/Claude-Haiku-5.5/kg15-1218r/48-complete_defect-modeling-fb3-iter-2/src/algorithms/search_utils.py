"""Shared helpers for maze generation connectivity and search algorithms.

Coordinate convention: every coordinate is a [row, column] pair.
Maze convention: 0 = open path, 1 = wall.
"""

from collections import deque

import numpy as np

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def parse_point(point, shape, name):
    """Validate a [row, column] point against a matrix shape.

    Returns a tuple (row, column) of Python ints.
    Raises TypeError for wrong types and ValueError for bad values/bounds.
    """
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} point must be a list or tuple [row, column]")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} point coordinates must be integers, got {value!r}")
        coords.append(int(value))
    row, col = coords
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} point {[row, col]} is out of bounds for maze of shape {tuple(shape)}"
        )
    return (row, col)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search.

    Returns (grid, start, end) where grid is a numpy array of 0/1 values.
    Raises TypeError or ValueError with a descriptive message on failure.
    """
    if maze_matrix is None:
        raise ValueError("Maze matrix is None")
    try:
        grid = np.asarray(maze_matrix)
    except Exception as exc:  # pragma: no cover - defensive
        raise TypeError(f"Maze matrix cannot be converted to an array: {exc}")
    if grid.size == 0:
        raise ValueError("Maze matrix is empty")
    if grid.ndim != 2:
        raise ValueError(f"Maze matrix must be 2-dimensional, got {grid.ndim} dimensions")
    if not (np.issubdtype(grid.dtype, np.number) or np.issubdtype(grid.dtype, np.bool_)):
        raise TypeError(f"Maze matrix contains non-numeric values (dtype {grid.dtype})")
    if not np.isin(grid, [0, 1]).all():
        raise ValueError("Maze matrix values must be 0 (open) or 1 (wall)")
    start = parse_point(start_point, grid.shape, "start")
    end = parse_point(end_point, grid.shape, "end")
    if grid[start] != 0:
        raise ValueError(f"Start point {list(start)} is a wall")
    if grid[end] != 0:
        raise ValueError(f"End point {list(end)} is a wall")
    return grid, start, end


def open_neighbors(walkable, node):
    """Yield the 4-connected open neighbours of node."""
    row, col = node
    height, width = walkable.shape
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and walkable[n_row, n_col]:
            yield (n_row, n_col)


def reconstruct_path(parents, end):
    """Rebuild a [row, column] coordinate list from a parent map."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def make_result(algorithm, found, path, explored, search_time, error=None):
    """Build the standard result dictionary returned by all solvers."""
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": int(len(path)),
        "search_time": float(search_time),
        "error": error,
    }


def reachable_cells(walkable, start):
    """Return the set of open cells reachable from start."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbor in open_neighbors(walkable, node):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return seen


def count_components(walkable):
    """Count 4-connected components of open cells."""
    height, width = walkable.shape
    seen = np.zeros((height, width), dtype=bool)
    components = 0
    for row in range(height):
        for col in range(width):
            if walkable[row, col] and not seen[row, col]:
                components += 1
                seen[row, col] = True
                stack = [(row, col)]
                while stack:
                    node = stack.pop()
                    for neighbor in open_neighbors(walkable, node):
                        if not seen[neighbor]:
                            seen[neighbor] = True
                            stack.append(neighbor)
    return components
