"""Maze format and solvability validation."""

import numpy as np

from algorithms.common import bfs_distances, check_point_in_maze, parse_point


class MazeValidator:
    """Checks value range, data type, shape and start-to-end reachability.

    Validation never raises; problems are returned as error messages.
    """

    def __init__(self, check_values=True, check_reachability=True):
        self.check_values = check_values
        self.check_reachability = check_reachability

    @staticmethod
    def _result(errors):
        return {"valid": len(errors) == 0, "error_messages": errors}

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix and optional start/end points.

        Returns:
            dict with 'valid' (bool) and 'error_messages' (list[str]).
        """
        errors = []
        if maze_matrix is None:
            errors.append("Invalid maze: maze_matrix is None")
            return self._result(errors)
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"Incorrect data type: maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return self._result(errors)
        if maze_matrix.size == 0:
            errors.append("Invalid maze: maze_matrix is empty")
            return self._result(errors)
        if maze_matrix.ndim != 2:
            errors.append(
                f"Incorrect shape: maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}"
            )
            return self._result(errors)
        if maze_matrix.dtype.kind not in "iu":
            errors.append(f"Incorrect data type: maze_matrix must have an integer dtype, got {maze_matrix.dtype}")
            return self._result(errors)

        if self.check_values:
            invalid = (maze_matrix != 0) & (maze_matrix != 1)
            invalid_count = int(np.count_nonzero(invalid))
            if invalid_count > 0:
                examples = np.unique(maze_matrix[invalid])[:5].tolist()
                errors.append(
                    f"Invalid values: {invalid_count} element(s) are neither 0 (path) nor 1 (wall), "
                    f"examples: {examples}"
                )
                return self._result(errors)

        start = None
        end = None
        if start_point is not None:
            try:
                start = check_point_in_maze(maze_matrix, start_point, "start_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = check_point_in_maze(maze_matrix, end_point, "end_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))

        if self.check_reachability and start is not None and end is not None and not errors:
            distances = bfs_distances(maze_matrix, start)
            if distances[end[0]][end[1]] < 0:
                errors.append(
                    f"Unreachable maze: end_point {list(end)} is not reachable from start_point {list(start)}"
                )
        return self._result(errors)
