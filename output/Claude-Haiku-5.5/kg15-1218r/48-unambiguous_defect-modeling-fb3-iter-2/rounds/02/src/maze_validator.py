"""Maze validation: format, values, coordinates and connectivity checks.

`valid` reflects format errors (type, dimensions, values, dtype) and
endpoint errors (format, bounds, walls, reachability between the endpoints).
Connectivity of the open cells is reported through `connected`,
`component_count` and a warning message, so a well-formed but disconnected
matrix is still format-valid.
"""

import numpy as np

from algorithms.common import (
    NUMERIC_KINDS,
    bfs_distances,
    count_open_components,
    parse_coordinate,
)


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
        matrix = maze_matrix
        if isinstance(matrix, (list, tuple)):
            try:
                matrix = np.asarray(matrix)
            except Exception as exc:
                errors.append(f"maze matrix could not be converted to an array: {exc}")
                return
        if not isinstance(matrix, np.ndarray):
            errors.append(f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
            return
        if matrix.size == 0:
            errors.append("maze matrix is empty")
            return
        if matrix.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {matrix.ndim} dimension(s)")
            return
        info["shape"] = [int(matrix.shape[0]), int(matrix.shape[1])]
        if matrix.dtype.kind not in NUMERIC_KINDS:
            errors.append(f"maze matrix has non-numeric dtype {matrix.dtype}; "
                          "maze values must be numeric 0 and 1")
            return

        invalid = ~np.isin(matrix, [0, 1])
        if invalid.any():
            first = [int(x) for x in np.argwhere(invalid)[0]]
            errors.append(
                f"maze matrix contains {int(invalid.sum())} value(s) other than 0 and 1 "
                f"(first at {first})")
            return

        height, width = matrix.shape
        if self.strict_mode:
            if height % 2 == 0 or width % 2 == 0:
                errors.append("strict mode: maze dimensions must be odd")
            border_walls = (np.all(matrix[0, :] == 1) and np.all(matrix[-1, :] == 1)
                            and np.all(matrix[:, 0] == 1) and np.all(matrix[:, -1] == 1))
            if not border_walls:
                errors.append("strict mode: the outer border must consist of walls")

        grid = matrix.astype(np.uint8)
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
