"""Shared helpers, input validation and the PathSolver base class."""

import numbers
import time

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def validate_size(size):
    """Validate a maze size (number of cells per side) and return it as int."""
    if isinstance(size, bool) or not isinstance(size, numbers.Integral):
        raise ValueError(f"size must be an integer, got {type(size).__name__}")
    size = int(size)
    if size < 1:
        raise ValueError(f"size must be a positive integer, got {size}")
    return size


def parse_point(point, name="point"):
    """Parse a [row, column] coordinate into a tuple of ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a coordinate pair [row, column]")
    for value in point:
        if isinstance(value, bool) or not isinstance(value, numbers.Integral):
            raise ValueError(f"{name} coordinates must be integers, got {point}")
    return int(point[0]), int(point[1])


def validate_cell_start(point, cells):
    """Validate a starting cell index for a maze with cells x cells cells."""
    cell = parse_point(point, "start_point")
    if not (0 <= cell[0] < cells and 0 <= cell[1] < cells):
        raise ValueError(
            f"start_point {list(cell)} is out of bounds for a maze with {cells}x{cells} cells"
        )
    return cell


def cell_to_matrix(cell):
    """Convert a cell index into its matrix coordinate."""
    return (2 * cell[0] + 1, 2 * cell[1] + 1)


def parse_maze(maze_matrix):
    """Validate and convert a maze matrix into a 2D numeric numpy array."""
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    elif isinstance(maze_matrix, (list, tuple)):
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"maze_matrix could not be converted to an array: {exc}") from exc
    else:
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray or list, got {type(maze_matrix).__name__}"
        )
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if not (np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_):
        raise ValueError(f"maze_matrix must contain numeric values, got dtype {arr.dtype}")
    return arr


def prepare_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search; return (maze, start, end)."""
    maze = parse_maze(maze_matrix)
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    rows, cols = maze.shape
    for name, point in (("start_point", start), ("end_point", end)):
        if not (0 <= point[0] < rows and 0 <= point[1] < cols):
            raise ValueError(
                f"{name} {list(point)} is out of bounds for maze of shape {maze.shape}"
            )
        if maze[point] != 0:
            raise ValueError(f"{name} {list(point)} is a wall, not a path cell")
    return maze, start, end


def open_neighbors(maze, node):
    """Return the 4-connected neighbours of node that are path cells (value 0)."""
    row, col = node
    rows, cols = maze.shape
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == 0:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parent, end):
    """Rebuild a start-to-end node sequence from a parent mapping."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def to_coordinate_list(nodes):
    """Convert a sequence of (row, col) tuples into lists of ints."""
    return [[int(row), int(col)] for row, col in nodes]


class PathSolver:
    """Base class for all pathfinding solvers."""

    name = "base"

    def solve(self, maze_matrix, start_point, end_point):
        """Solve the maze; must be implemented by subclasses."""
        raise NotImplementedError

    def build_result(self, found, path, explored, search_time, path_length, error=None):
        """Build the standard result dictionary returned by every solver."""
        result = {
            "found_solution": bool(found),
            "path": to_coordinate_list(path),
            "explored_nodes_count": int(explored),
            "path_length": int(path_length),
            "search_time": float(search_time),
            "algorithm": self.name,
        }
        if error is not None:
            result["error"] = error
        return result

    def failure(self, message):
        """Return a failed result carrying an error message."""
        return self.build_result(False, [], 0, 0.0, 0, error=message)

    @staticmethod
    def now():
        """Return a high resolution timestamp."""
        return time.perf_counter()
