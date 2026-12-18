"""Maze format, coordinate and connectivity validation."""

import numpy as np

from algorithms.common import is_integer, is_open_region_connected
from config import PATH


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def check_format(self, maze_matrix):
        """Return a list of format error messages (empty if the format is valid).

        Checks: ndarray type, non-empty, 2-D shape, integer (uint8-compatible)
        dtype, and that every value lies in the allowed range {0, 1}.
        """
        if maze_matrix is None:
            return ["maze_matrix is None; a numpy.ndarray is required."]
        if not isinstance(maze_matrix, np.ndarray):
            return [
                "maze_matrix has an incorrect data type: expected numpy.ndarray, "
                f"got {type(maze_matrix).__name__}."
            ]
        if maze_matrix.size == 0:
            return ["maze_matrix is empty (no elements)."]
        if maze_matrix.ndim != 2:
            return [
                f"maze_matrix format is invalid: must be 2-dimensional, "
                f"got {maze_matrix.ndim} dimensions."
            ]
        if maze_matrix.dtype.kind not in "bui":
            return [
                "maze_matrix has an incorrect data type: expected an integer "
                f"(uint8) matrix with values 0/1, got dtype {maze_matrix.dtype}."
            ]
        invalid_mask = (maze_matrix != 0) & (maze_matrix != 1)
        if np.any(invalid_mask):
            invalid = np.unique(maze_matrix[invalid_mask])[:5].tolist()
            return [
                "maze_matrix value range error: values must be 0 (path) or 1 (wall); "
                f"found out-of-range values {invalid}."
            ]
        return []

    def check_point(self, maze_matrix, point, name):
        """Return error messages for a coordinate that must be an open cell in the maze."""
        if isinstance(point, np.ndarray):
            point = point.tolist()
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            return [f"{name} must be a [row, column] list of two integers, got {point!r}."]
        row, col = point
        if not is_integer(row) or not is_integer(col):
            return [f"{name} coordinates must be integers, got {list(point)!r}."]
        rows, cols = maze_matrix.shape
        if not (0 <= row < rows and 0 <= col < cols):
            return [
                f"{name} {[int(row), int(col)]} is out of bounds for maze of shape "
                f"({rows}, {cols})."
            ]
        if int(maze_matrix[row, col]) != PATH:
            return [f"{name} {[int(row), int(col)]} is a wall cell (value 1)."]
        return []

    def check_connectivity(self, maze_matrix):
        """Return a dict with 'connected' (bool) and 'error_messages' (list)."""
        errors = self.check_format(maze_matrix)
        if errors:
            return {"connected": False, "error_messages": errors}
        if not np.any(maze_matrix == PATH):
            return {
                "connected": False,
                "error_messages": ["maze contains no open (0) cells."],
            }
        if is_open_region_connected(maze_matrix):
            return {"connected": True, "error_messages": []}
        return {
            "connected": False,
            "error_messages": [
                "maze is disconnected: not all open (0) cells are reachable from each other."
            ],
        }

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Fully validate a maze: format, optional endpoints and global connectivity.

        Returns a dict with 'valid' (bool), 'is_valid' (bool) and
        'error_messages' (list of str).
        """
        errors = self._structure_errors(maze_matrix)
        if not errors:
            if start_point is not None:
                errors.extend(self.check_point(maze_matrix, start_point, "start_point"))
            if end_point is not None:
                errors.extend(self.check_point(maze_matrix, end_point, "end_point"))
        if not errors and not is_open_region_connected(maze_matrix):
            errors.append(
                "maze is disconnected: not all open (0) cells are reachable from each other."
            )
        return self._result(errors)

    def validate_for_search(self, maze_matrix, start_point=None, end_point=None):
        """Validate only what pathfinding needs: format, open endpoints in bounds.

        Global connectivity is not required, so a disconnected maze can still be
        searched (the search simply reports no path).
        """
        errors = self._structure_errors(maze_matrix)
        if not errors:
            if start_point is None:
                errors.append("start_point is required for pathfinding.")
            else:
                errors.extend(self.check_point(maze_matrix, start_point, "start_point"))
            if end_point is None:
                errors.append("end_point is required for pathfinding.")
            else:
                errors.extend(self.check_point(maze_matrix, end_point, "end_point"))
        return self._result(errors)

    def _structure_errors(self, maze_matrix):
        errors = self.check_format(maze_matrix)
        if not errors and not np.any(maze_matrix == PATH):
            errors.append("maze contains no open (0) cells.")
        return errors

    @staticmethod
    def _result(errors):
        return {
            "valid": len(errors) == 0,
            "is_valid": len(errors) == 0,
            "error_messages": list(errors),
        }
