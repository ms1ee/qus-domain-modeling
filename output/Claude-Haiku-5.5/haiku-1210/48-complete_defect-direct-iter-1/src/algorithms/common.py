"""Shared helpers for maze generation and solving algorithms.

Conventions:
    * Maze matrices are 2-D numpy arrays with dtype uint8.
    * 0 denotes an open cell (passage), 1 denotes a wall.
    * Coordinates are [row, column] pairs.
"""

from collections import deque

import numpy as np

PATH_VALUE = 0
WALL_VALUE = 1

# Four-directional neighbour offsets (row, column).
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def validate_maze(maze_matrix):
    """Validate a maze matrix and return it as a uint8 numpy array.

    Raises:
        ValueError: if the matrix is None, empty, not 2-D, or contains values other than 0/1.
        TypeError: if the matrix cannot be converted or does not hold integer values.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:
            raise TypeError(
                f"maze_matrix could not be converted to a numpy array: {exc}"
            ) from exc
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype == np.bool_:
        arr = arr.astype(np.uint8)
    if not np.issubdtype(arr.dtype, np.integer):
        raise TypeError(
            f"maze_matrix must contain integer values (0 or 1), got dtype {arr.dtype}"
        )
    if not np.all((arr == PATH_VALUE) | (arr == WALL_VALUE)):
        raise ValueError("maze_matrix values must be only 0 (path) or 1 (wall)")
    return arr.astype(np.uint8)


def parse_point(point, name, shape):
    """Parse and bounds-check a [row, column] coordinate.

    Returns:
        tuple: (row, column) as Python ints.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a [row, column] sequence")
    try:
        values = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] sequence") from exc
    if len(values) != 2:
        raise ValueError(
            f"{name} must contain exactly two values [row, column], got {len(values)}"
        )
    coords = []
    for value in values:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(
                f"{name} coordinates must be integers, got {type(value).__name__}"
            )
        coords.append(int(value))
    row, col = coords
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape ({rows}, {cols})"
        )
    return (row, col)


def check_solver_inputs(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a solver.

    Returns:
        tuple: (maze uint8 ndarray, start tuple, end tuple)
    """
    maze = validate_maze(maze_matrix)
    start = parse_point(start_point, "start_point", maze.shape)
    end = parse_point(end_point, "end_point", maze.shape)
    if maze[start] == WALL_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall")
    if maze[end] == WALL_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall")
    return maze, start, end


def passable_neighbors(maze, node):
    """Yield the open four-directional neighbours of a node."""
    rows, cols = maze.shape
    r, c = node
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH_VALUE:
            yield (nr, nc)


def reconstruct_path(parent, end):
    """Rebuild a path from a parent map. Returns a list of (row, col) tuples."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def make_solver_result(algorithm, found, path, explored, elapsed):
    """Build the standard solver result dictionary."""
    path_list = [[int(r), int(c)] for r, c in path] if found else []
    path_length = len(path) - 1 if found else 0
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": int(path_length),
        "search_time": float(elapsed),
        "error": None,
    }


def error_solver_result(algorithm, message):
    """Build a solver result describing an error."""
    return {
        "algorithm": algorithm,
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
        "error": message,
    }


def connected_components(maze):
    """Label connected open regions (4-connectivity).

    Returns:
        tuple: (labels ndarray int32 with -1 for walls, number of components)
    """
    rows, cols = maze.shape
    labels = np.full(maze.shape, -1, dtype=np.int32)
    count = 0
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] == PATH_VALUE and labels[r, c] == -1:
                labels[r, c] = count
                queue = deque([(r, c)])
                while queue:
                    node = queue.popleft()
                    for nb in passable_neighbors(maze, node):
                        if labels[nb] == -1:
                            labels[nb] = count
                            queue.append(nb)
                count += 1
    return labels, count


def normalize_size(size):
    """Convert a size argument (int or (rows, cols)) into (rows, cols).

    Raises:
        TypeError: for non-integer sizes.
        ValueError: for non-positive sizes.
    """
    if isinstance(size, (bool, np.bool_)):
        raise TypeError("size must be an integer or a (rows, columns) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    else:
        if isinstance(size, (str, bytes, dict)):
            raise TypeError("size must be an integer or a (rows, columns) pair")
        try:
            values = list(size)
        except TypeError as exc:
            raise TypeError("size must be an integer or a (rows, columns) pair") from exc
        if len(values) != 2:
            raise ValueError("size must contain exactly two values (rows, columns)")
        for value in values:
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
                raise TypeError(f"size values must be integers, got {type(value).__name__}")
        rows, cols = int(values[0]), int(values[1])
    if rows <= 0 or cols <= 0:
        raise ValueError(f"size must be positive, got ({rows}, {cols})")
    return rows, cols


def cell_grid_shape(rows, cols):
    """Return the shape of the logical cell grid for a maze of (rows, cols).

    Cells live at even matrix indices (2i, 2j); odd indices are walls or passages.
    """
    return (rows + 1) // 2, (cols + 1) // 2


def make_generation_result(algorithm, maze, start_matrix, end_matrix, elapsed, size):
    """Build the standard successful generation result."""
    total = int(maze.size)
    open_cells = int(np.count_nonzero(maze == PATH_VALUE))
    return {
        "success": True,
        "error": None,
        "algorithm": algorithm,
        "maze_matrix": maze,
        "start_point": [int(start_matrix[0]), int(start_matrix[1])],
        "end_point": [int(end_matrix[0]), int(end_matrix[1])],
        "generation_time": float(elapsed),
        "size": [int(size[0]), int(size[1])],
        "statistics": {
            "total_cells": total,
            "open_cells": open_cells,
            "wall_cells": total - open_cells,
            "generation_time": float(elapsed),
        },
    }


def error_generation_result(algorithm, message):
    """Build a generation result describing an error."""
    return {
        "success": False,
        "error": message,
        "algorithm": algorithm,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
        "size": None,
        "statistics": {},
    }
