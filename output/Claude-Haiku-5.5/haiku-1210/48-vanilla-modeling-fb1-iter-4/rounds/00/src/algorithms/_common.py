"""Shared helpers for generators, solvers, validators and utilities."""

from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def to_coord(point, name="point"):
    """Convert a [row, column] sequence into a tuple of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a sequence [row, column]")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence [row, column]") from exc
    if len(items) != 2:
        raise ValueError(
            f"{name} must contain exactly 2 values [row, column], got {len(items)}"
        )
    values = []
    for value in items:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} components must be integers, got {value!r}")
        values.append(int(value))
    return (values[0], values[1])


def validate_dimensions(rows, cols):
    """Validate positive integer grid dimensions and return them as ints."""
    for label, value in (("rows", rows), ("cols", cols)):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{label} must be an integer, got {value!r}")
        if value <= 0:
            raise ValueError(f"{label} must be a positive integer, got {value}")
    return int(rows), int(cols)


def validate_cell(cell, rows, cols):
    """Ensure a cell coordinate lies inside a rows x cols cell grid."""
    r, c = cell
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"start cell {[r, c]} is out of bounds for a {rows}x{cols} cell grid"
        )


def check_maze_matrix(maze_matrix):
    """Validate that the object is a non-empty 2D binary integer matrix."""
    if not isinstance(maze_matrix, np.ndarray):
        raise ValueError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"
        )
    if not (np.issubdtype(maze_matrix.dtype, np.integer) or maze_matrix.dtype == np.bool_):
        raise ValueError(
            f"maze_matrix must have an integer dtype, got {maze_matrix.dtype}"
        )
    if not np.isin(maze_matrix, (0, 1)).all():
        bad = sorted({int(v) for v in np.unique(maze_matrix) if int(v) not in (0, 1)})
        raise ValueError(f"maze_matrix contains values other than 0 and 1: {bad[:10]}")
    return maze_matrix


def check_point_in_maze(maze, coord, name):
    """Ensure a coordinate is inside the maze and on a path cell."""
    h, w = maze.shape
    r, c = coord
    if not (0 <= r < h and 0 <= c < w):
        raise ValueError(f"{name} {[r, c]} is out of bounds for maze shape {(h, w)}")
    if maze[r, c] != 0:
        raise ValueError(f"{name} {[r, c]} lies on a wall (value 1)")


def validate_endpoints(maze_matrix, start_point, end_point):
    """Validate maze and endpoints; return (maze, start_tuple, end_tuple)."""
    maze = check_maze_matrix(maze_matrix)
    start = to_coord(start_point, "start_point")
    end = to_coord(end_point, "end_point")
    check_point_in_maze(maze, start, "start_point")
    check_point_in_maze(maze, end, "end_point")
    return maze, start, end


def iter_neighbors(maze, node):
    """Yield 4-connected passable neighbours of a node."""
    r, c = node
    h, w = maze.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < h and 0 <= nc < w and maze[nr, nc] == 0:
            yield (nr, nc)


def reconstruct_path(parents, end):
    """Rebuild a [row, col] path from a parent map ending at `end`."""
    path = []
    current = end
    while current is not None:
        path.append([int(current[0]), int(current[1])])
        current = parents[current]
    path.reverse()
    return path


def build_result(algorithm, found, path, explored, elapsed):
    """Build the standard pathfinding result dictionary."""
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": None,
    }


def passable_coords(maze):
    """Return all passable coordinates as (row, col) tuples in row-major order."""
    return [(int(r), int(c)) for r, c in np.argwhere(maze == 0)]


def reachable_cells(maze, start):
    """Return the set of passable cells reachable from `start` (4-connected)."""
    visited = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in iter_neighbors(maze, node):
            if nb not in visited:
                visited.add(nb)
                queue.append(nb)
    return visited


def is_connected(maze):
    """Return True if all passable cells form a single connected region."""
    coords = passable_coords(maze)
    if not coords:
        return False
    return len(reachable_cells(maze, coords[0])) == len(coords)
