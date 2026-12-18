"""Maze format and solvability validation."""

import numpy as np

from algorithms.common import bfs_distances, to_point


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
            - matrix type and numeric data type
            - 2-D shape and non-empty content
            - values restricted to 0 and 1
            - start/end points inside the maze and on path cells
            - reachability from start to end (when both points are given)

        Returns:
            dict with valid (bool), errors (list of messages), error_message (str),
            and reachable (bool or None when not checked).
        """
        errors = []
        maze = self._check_matrix(maze_matrix, errors)
        start = self._parse_point(start_point, "start_point", errors)
        end = self._parse_point(end_point, "end_point", errors)

        reachable = None
        if maze is not None:
            start_ok = start is not None and self._check_point(maze, start, "start_point", errors)
            end_ok = end is not None and self._check_point(maze, end, "end_point", errors)
            if start_ok and end_ok:
                reachable = end in bfs_distances(maze, start)
                if not reachable:
                    errors.append(
                        f"end point {list(end)} is not reachable from start point {list(start)} "
                        f"(maze is disconnected)"
                    )

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "error_message": "; ".join(errors),
            "message": "Maze is valid" if not errors else "Maze validation failed",
            "reachable": reachable,
        }

    @staticmethod
    def _check_matrix(maze_matrix, errors):
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        if isinstance(maze_matrix, np.ndarray):
            arr = maze_matrix
        elif isinstance(maze_matrix, (list, tuple)):
            try:
                arr = np.asarray(maze_matrix)
            except Exception:  # ragged nested lists
                errors.append("maze matrix is ragged and cannot be converted to a numeric array")
                return None
        else:
            errors.append(
                f"incorrect data type {type(maze_matrix).__name__}: maze matrix must be a numpy.ndarray or list"
            )
            return None

        if arr.size == 0:
            errors.append("maze matrix is empty")
            return None

        numeric = arr.dtype == np.bool_ or np.issubdtype(arr.dtype, np.integer)
        if not numeric:
            errors.append(
                f"incorrect data type {arr.dtype}: maze matrix must contain integer values (uint8 expected)"
            )
        if arr.ndim != 2:
            errors.append(f"incorrect shape {arr.shape}: maze matrix must be 2-dimensional")
            return None
        if not numeric:
            return None

        invalid = ~((arr == 0) | (arr == 1))
        if invalid.any():
            bad_values = np.unique(arr[invalid])
            sample = ", ".join(str(v) for v in bad_values[:5])
            errors.append(
                f"maze matrix contains {int(invalid.sum())} value(s) other than 0 and 1 (e.g. {sample})"
            )
            return None
        return arr

    @staticmethod
    def _parse_point(point, name, errors):
        if point is None:
            return None
        try:
            return to_point(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None

    @staticmethod
    def _check_point(maze, point, name, errors):
        r, c = point
        if not (0 <= r < maze.shape[0] and 0 <= c < maze.shape[1]):
            errors.append(f"{name} {list(point)} is out of bounds for maze shape {maze.shape}")
            return False
        if maze[r, c] == 0:
            errors.append(f"{name} {list(point)} is a wall (value 0)")
            return False
        return True
