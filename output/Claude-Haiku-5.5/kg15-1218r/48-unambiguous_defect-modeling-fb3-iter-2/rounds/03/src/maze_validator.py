"""Maze validation: format, values, coordinates and connectivity checks.

`valid` reflects format errors (type, dimensions, dtype, values) and
endpoint errors (format, bounds, walls, reachability between the endpoints).
Connectivity of the open cells is reported through `connected`,
`component_count` and a warning message, so a well-formed but disconnected
matrix is still format-valid.

The maze must be a numpy.ndarray with an integer (or bool) dtype whose values
are only 0 (path) and 1 (wall), as specified by the data format requirements.
"""

import numpy as np

from algorithms.common import (
    bfs_distances,
    count_open_components,
    parse_coordinate,
)

ALLOWED_KINDS = ("b", "i", "u")


class MazeValidator:
    """Checks maze matrices and optional start/end points."""

    def __init__(self, strict_mode=False):
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with keys:
            valid (bool): no format or endpoint errors
            error_messages (list of str): format/endpoint errors plus warnings
            errors (list of str): format/endpoint errors only
            warnings (list of str): connectivity warnings
            error_message / message (str summary)
            shape, open_cells, component_count, connected
        """
        errors = []
        warnings = []
        info = {"shape": None, "open_cells": 0, "component_count": 0, "connected": False}
        try:
            self._check(maze_matrix, start_point, end_point, errors, warnings, info)
        except Exception as exc:
            errors.append(f"unexpected validation failure: {exc}")
        all_messages = errors + warnings
        joined = "; ".join(all_messages) if all_messages else None
        return {
            "valid": not errors,
            "error_messages": list(all_messages),
            "errors": list(errors),
            "warnings": list(warnings),
            "error_message": joined,
            "message": joined if joined else "maze is valid",
            "shape": info["shape"],
            "open_cells": info["open_cells"],
            "component_count": info["component_count"],
            "connected": info["connected"],
        }

    def _check(self, maze_matrix, start_point, end_point, errors, warnings, info):
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"incorrect data type: maze matrix must be a numpy.ndarray, "
                f"got {type(maze_matrix).__name__}")
            return
        if maze_matrix.size == 0:
            errors.append("maze matrix is empty")
            return
        if maze_matrix.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)")
            return
        info["shape"] = [int(maze_matrix.shape[0]), int(maze_matrix.shape[1])]
        if maze_matrix.dtype.kind not in ALLOWED_KINDS:
            errors.append(
                f"incorrect data type {maze_matrix.dtype}: maze matrix must use an integer "
                "dtype (uint8) with values 0 and 1")
            return

        invalid = ~np.isin(maze_matrix, [0, 1])
        if invalid.any():
            first = [int(x) for x in np.argwhere(invalid)[0]]
            errors.append(
                f"maze matrix contains {int(invalid.sum())} value(s) other than 0 and 1 "
                f"(first at {first})")
            return

        height, width = maze_matrix.shape
        if self.strict_mode:
            if height % 2 == 0 or width % 2 == 0:
                errors.append("strict mode: maze dimensions must be odd")
            border_walls = (np.all(maze_matrix[0, :] == 1) and np.all(maze_matrix[-1, :] == 1)
                            and np.all(maze_matrix[:, 0] == 1) and np.all(maze_matrix[:, -1] == 1))
            if not border_walls:
                errors.append("strict mode: the outer border must consist of walls")

        grid = maze_matrix.astype(np.uint8)
        info["open_cells"] = int(np.count_nonzero(grid == 0))
        if info["open_cells"] == 0:
            errors.append("maze has no open cells (path)")
            return

        components = count_open_components(grid)
        info["component_count"] = components
        info["connected"] = components == 1
        if components > 1:
            warnings.append(f"maze is disconnected: found {components} separate open regions")

        start = end = None
        if start_point is not None:
            start, error = parse_coordinate(start_point, grid.shape, "start_point")
            if error is not None:
                errors.append(error)
            elif grid[start] == 1:
                errors.append(f"start_point {list(start)} is a wall")
        if end_point is not None:
            end, error = parse_coordinate(end_point, grid.shape, "end_point")
            if error is not None:
                errors.append(error)
            elif grid[end] == 1:
                errors.append(f"end_point {list(end)} is a wall")

        if start is not None and end is not None and grid[start] == 0 and grid[end] == 0:
            if end not in bfs_distances(grid, start):
                errors.append(
                    f"end_point {list(end)} is not reachable from start_point {list(start)}")
