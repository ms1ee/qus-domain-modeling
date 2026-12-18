"""Shared infrastructure for the pathfinding algorithms."""

import time

from config import PATH_VALUE, NEIGHBOR_OFFSETS
from maze_validator import to_maze_array, parse_coordinate, is_in_bounds, invalid_values


def prepare_inputs(maze_matrix, start_point, end_point):
    """Validate solver inputs.

    Returns:
        (grid, start, end, error) where grid is a list of lists of bools
        (True = open path), start/end are (row, col) tuples, and error is
        None on success or a descriptive message otherwise.
    """
    try:
        arr = to_maze_array(maze_matrix)
        start = parse_coordinate(start_point, "start point")
        end = parse_coordinate(end_point, "end point")
    except (TypeError, ValueError) as exc:
        return None, None, None, str(exc)

    bad = invalid_values(arr)
    if bad:
        return None, None, None, f"maze matrix contains values other than 0 and 1: {bad}"

    for label, point in (("start", start), ("end", end)):
        if not is_in_bounds(point, arr.shape):
            return None, None, None, (
                f"{label} point {list(point)} is out of bounds for maze shape {arr.shape}")
        if arr[point] != PATH_VALUE:
            return None, None, None, f"{label} point {list(point)} lies on a wall"

    grid = (arr == PATH_VALUE).tolist()
    return grid, start, end, None


def open_neighbors(grid, cell):
    """Yield open 4-connected neighbours of a cell."""
    rows = len(grid)
    cols = len(grid[0])
    r, c = cell
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc]:
            yield (nr, nc)


def reconstruct_path(parent, end):
    """Rebuild the start->end path from a parent map (start maps to None)."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def build_result(algorithm, space_complexity, path, explored, search_time,
                 visit_order=None, error=None):
    """Build the standard result dictionary returned by every solver."""
    found = path is not None
    coords = [[int(r), int(c)] for r, c in path] if found else []
    order = [[int(r), int(c)] for r, c in (visit_order or [])]
    return {
        "success": error is None,
        "algorithm": algorithm,
        "found_solution": found,
        "path": coords,
        "explored_nodes_count": int(explored),
        "path_length": max(len(coords) - 1, 0),
        "search_time": float(search_time),
        "space_complexity": space_complexity,
        "visit_order": order,
        "error": error,
    }


class BaseSolver:
    """Template for pathfinding solvers.

    Subclasses set ``name`` and ``space_complexity`` and implement ``_search``
    which returns ``(path_or_None, explored_count, visit_order)``.
    """

    name = "base"
    space_complexity = "O(V)"

    def __init__(self):
        self.last_visit_order = []

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start to end.

        Returns:
            dict with found_solution, path (list of [row, col] from start to end),
            explored_nodes_count, path_length (number of steps), search_time (seconds),
            space_complexity, visit_order, success and error.
        """
        grid, start, end, error = prepare_inputs(maze_matrix, start_point, end_point)
        if error is not None:
            return build_result(self.name, self.space_complexity, None, 0, 0.0, [], error)

        began = time.perf_counter()
        path, explored, order = self._search(grid, start, end)
        elapsed = time.perf_counter() - began
        self.last_visit_order = order
        return build_result(self.name, self.space_complexity, path, explored, elapsed, order, None)

    def _search(self, grid, start, end):
        raise NotImplementedError
