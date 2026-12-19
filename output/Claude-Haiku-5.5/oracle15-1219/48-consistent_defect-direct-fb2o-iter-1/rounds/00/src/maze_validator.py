"""Maze format and solvability validation."""

import numpy as np

from utils.grid import as_point, bfs_distances


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
            - maze_matrix is a numpy.ndarray with an integer/bool dtype
            - maze_matrix is non-empty and two-dimensional
            - all values are 0 or 1
            - start_point / end_point (if given) are in bounds and open
            - end_point is reachable from start_point (if both given)

        Returns:
            dict with valid (bool), errors (list[str]) and message (str).
        """
        errors = []
        arr = None

        if maze_matrix is None:
            errors.append("maze_matrix is None")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"incorrect data type: maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
        else:
            arr = maze_matrix
            if arr.dtype.kind not in "biu":
                errors.append(
                    f"incorrect data type {arr.dtype}: maze values must be integers or bool"
                )
            if arr.size == 0:
                errors.append("maze_matrix is empty")
            elif arr.ndim != 2:
                errors.append(f"incorrect shape {arr.shape}: maze_matrix must be 2-D")
            elif arr.dtype.kind in "biu":
                invalid = np.unique(arr[(arr != 0) & (arr != 1)])
                if invalid.size:
                    errors.append(
                        f"maze_matrix contains values other than 0 and 1: {invalid.tolist()[:10]}"
                    )

        if errors or arr is None:
            return self._result(errors)

        start = end = None
        if start_point is not None:
            try:
                start = as_point(start_point, arr.shape, "start_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
            else:
                if arr[start[0], start[1]] != 0:
                    errors.append(f"start_point {start} is a wall")
                    start = None

        if end_point is not None:
            try:
                end = as_point(end_point, arr.shape, "end_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
            else:
                if arr[end[0], end[1]] != 0:
                    errors.append(f"end_point {end} is a wall")
                    end = None

        if start is not None and end is not None and not errors:
            reachable = bfs_distances(arr == 0, start)
            if (end[0], end[1]) not in reachable:
                errors.append(f"end_point {end} is not reachable from start_point {start}")

        return self._result(errors)

    @staticmethod
    def _result(errors):
        valid = len(errors) == 0
        return {
            "valid": valid,
            "errors": list(errors),
            "message": "Maze is valid" if valid else "; ".join(errors),
        }
