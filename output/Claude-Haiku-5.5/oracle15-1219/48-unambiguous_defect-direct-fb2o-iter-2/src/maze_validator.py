"""Maze validation: format, data types, values, endpoints and connectivity."""

import numpy as np

from algorithms.common import (
    MazeError,
    bfs_distances,
    check_point_in_maze,
    count_components,
    parse_point,
)
from config import PATH


class MazeValidator:
    """Validates maze matrices and optional start/end points.

    Format rules enforced by this validator:
        * Input must be a numpy.ndarray or a list/tuple of rows (not a string,
          dict, scalar, or None).
        * Lists must be rectangular (no ragged rows) and must not mix types.
        * The matrix must be non-empty and exactly 2-dimensional.
        * Data type must be integer (e.g. uint8/int64). Floats, booleans,
          strings and objects are rejected.
        * Values must be only 0 (path) or 1 (wall).
        * The open region must be non-empty and connected.
        * Optional start/end points must be [row, col] pairs inside the maze
          on open cells, and end must be reachable from start.
    """

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Args:
            maze_matrix: numpy array or list of rows; integer values 0/1.
            start_point: optional [row, col] that must be an open cell in bounds.
            end_point: optional [row, col] that must be an open cell in bounds.

        Returns:
            dict with keys:
                valid (bool), success (bool), is_valid (bool),
                errors (list of str), error_message (str, '' when valid),
                message (str), info (dict: shape, open_cells, components,
                shortest_path_length).
        """
        errors = []
        info = {}

        maze, format_error = self._check_format(maze_matrix)
        if format_error is not None:
            errors.append(format_error)
            return self._result(errors, info)

        rows, cols = maze.shape
        info["shape"] = [int(rows), int(cols)]
        open_cells = int(np.count_nonzero(maze == PATH))
        info["open_cells"] = open_cells

        if open_cells == 0:
            errors.append("maze contains no open path cells (all values are walls)")
        else:
            components = count_components(maze)
            info["components"] = components
            if components > 1:
                errors.append(
                    f"maze is disconnected: found {components} separate open regions"
                )

        start = self._check_optional_point(maze, start_point, "start_point", errors)
        end = self._check_optional_point(maze, end_point, "end_point", errors)

        if start is not None and end is not None and open_cells > 0:
            dist = bfs_distances(maze, start)
            if dist[end] < 0:
                errors.append("end_point is not reachable from start_point")
            else:
                info["shortest_path_length"] = int(dist[end]) + 1
        return self._result(errors, info)

    @staticmethod
    def _check_format(maze_matrix):
        """Strict format check. Returns (uint8 maze or None, error message or None)."""
        if maze_matrix is None:
            return None, "format error: maze_matrix must not be None"
        if isinstance(maze_matrix, (str, bytes)):
            return None, "format error: maze_matrix must be a 2-D array or list of rows, not a string"
        if isinstance(maze_matrix, np.ndarray):
            arr = maze_matrix
        elif isinstance(maze_matrix, (list, tuple)):
            try:
                arr = np.asarray(maze_matrix)
            except Exception as exc:
                return None, f"format error: maze_matrix cannot be converted to an array: {exc}"
            if arr.dtype == object:
                return None, (
                    "format error: maze_matrix rows have inconsistent lengths "
                    "(ragged matrix) or mixed element types"
                )
        else:
            return None, (
                "format error: maze_matrix must be a numpy.ndarray or list of rows, "
                f"got type {type(maze_matrix).__name__}"
            )

        if arr.size == 0:
            return None, "format error: maze_matrix is empty"
        if arr.ndim != 2:
            return None, (
                f"format error: maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s) "
                f"with shape {tuple(arr.shape)}"
            )
        if arr.dtype.kind not in ("i", "u"):
            return None, (
                f"data type error: maze_matrix must contain integer values 0/1 "
                f"(e.g. uint8), got dtype {arr.dtype}"
            )
        if not np.all((arr == 0) | (arr == 1)):
            return None, (
                "value error: maze_matrix values must be only 0 (path) or 1 (wall), "
                "found other values"
            )
        return arr.astype(np.uint8), None

    @staticmethod
    def _check_optional_point(maze, point, name, errors):
        if point is None:
            return None
        try:
            parsed = parse_point(point, name)
            check_point_in_maze(maze, parsed, name)
            return parsed
        except MazeError as exc:
            errors.append(str(exc))
            return None

    @staticmethod
    def _result(errors, info):
        valid = not errors
        message = "maze is valid" if valid else "; ".join(errors)
        return {
            "valid": valid,
            "success": valid,
            "is_valid": valid,
            "errors": list(errors),
            "error_message": "" if valid else message,
            "message": message,
            "info": info,
        }
