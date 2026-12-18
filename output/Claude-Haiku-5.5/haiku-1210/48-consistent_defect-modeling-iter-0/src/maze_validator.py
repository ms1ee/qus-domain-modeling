"""Maze format and reachability validation."""

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import check_open, parse_point


class MazeValidator:
    """Validates maze matrices and, optionally, start/end reachability.

    check_value_range_only: when True only the 0/1 value range is checked;
    otherwise dimensionality and dtype are also verified.
    """

    def __init__(self, check_value_range_only=False):
        self.check_value_range_only = bool(check_value_range_only)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Return dict with key ``valid`` (bool) and ``error_messages`` (list[str])."""
        errors = []
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                "Incorrect data type: maze_matrix must be a numpy.ndarray, got %s"
                % type(maze_matrix).__name__
            )
            return self._result(errors)
        if maze_matrix.size == 0:
            errors.append("Empty maze: maze_matrix contains no elements")
            return self._result(errors)

        dtype = maze_matrix.dtype
        if not self.check_value_range_only:
            if maze_matrix.ndim != 2:
                errors.append(
                    "Incorrect shape: expected a 2-dimensional matrix, got shape %s"
                    % (maze_matrix.shape,)
                )
            if not np.issubdtype(dtype, np.integer):
                errors.append(
                    "Incorrect data type: expected an integer matrix (e.g. uint8 or int32), got %s"
                    % dtype
                )

        if not np.issubdtype(dtype, np.number):
            errors.append("Invalid values: maze_matrix contains non-numeric values (dtype %s)" % dtype)
            return self._result(errors)

        invalid = ~((maze_matrix == 0) | (maze_matrix == 1))
        if np.any(invalid):
            sample = np.unique(maze_matrix[invalid])[:5].tolist()
            errors.append(
                "Invalid values: %d element(s) are not 0 or 1 (examples: %s)"
                % (int(np.sum(invalid)), sample)
            )

        if maze_matrix.ndim == 2 and (start_point is not None or end_point is not None):
            self._check_endpoints(maze_matrix, start_point, end_point, errors)

        return self._result(errors)

    def _check_endpoints(self, maze_matrix, start_point, end_point, errors):
        shape = maze_matrix.shape
        start = end = None
        if start_point is not None:
            try:
                start = parse_point(start_point, "start_point", shape)
                check_open(maze_matrix, start, "start_point")
            except (TypeError, ValueError) as exc:
                errors.append("Invalid start point: %s" % exc)
                start = None
        if end_point is not None:
            try:
                end = parse_point(end_point, "end_point", shape)
                check_open(maze_matrix, end, "end_point")
            except (TypeError, ValueError) as exc:
                errors.append("Invalid end point: %s" % exc)
                end = None

        if start is None or end is None or errors:
            return
        try:
            outcome = BFSSolver().solve(maze_matrix, start, end)
        except (TypeError, ValueError) as exc:
            errors.append("Reachability check failed: %s" % exc)
            return
        if not outcome.found:
            errors.append(
                "Unreachable maze: no path from start %s to end %s"
                % (list(start), list(end))
            )

    @staticmethod
    def _result(errors):
        valid = not errors
        return {
            "valid": valid,
            "is_valid": valid,
            "error_messages": list(errors),
            "errors": list(errors),
        }
