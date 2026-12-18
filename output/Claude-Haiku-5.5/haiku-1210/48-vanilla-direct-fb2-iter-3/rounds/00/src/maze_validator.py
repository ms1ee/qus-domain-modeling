"""Maze format and solvability validation."""

import numpy as np

from algorithms.common import count_open_regions, normalize_point, reachable_cells


def check_maze_format(maze_matrix):
    """Return a list of format error messages (empty list means well-formed).

    Checks: numpy.ndarray type, non-empty, 2-D shape, uint8 dtype and
    values restricted to 0 and 1.
    """
    errors = []
    if not isinstance(maze_matrix, np.ndarray):
        errors.append(
            f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
        return errors
    if maze_matrix.size == 0:
        errors.append("maze matrix is empty")
        return errors
    if maze_matrix.ndim != 2:
        errors.append(
            f"incorrect shape {maze_matrix.shape}: maze matrix must be 2-dimensional"
        )
    if maze_matrix.dtype != np.uint8:
        errors.append(f"incorrect data type {maze_matrix.dtype}, expected uint8")
    if not (np.issubdtype(maze_matrix.dtype, np.number) or maze_matrix.dtype == np.bool_):
        errors.append(f"non-numeric data type {maze_matrix.dtype} is not allowed")
    else:
        invalid = ~np.isin(maze_matrix, (0, 1))
        if invalid.any():
            bad_values = np.unique(maze_matrix[invalid])[:5].tolist()
            errors.append(
                f"matrix contains values other than 0 and 1 (examples: {bad_values})"
            )
    return errors


class MazeValidator:
    """Validate maze matrices and optional start/end reachability."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with:
            valid (bool), errors (list of str), error_message (str),
            message (str), connected (bool), reachable (bool or None),
            shape (list or None).
        """
        errors = check_maze_format(maze_matrix)
        result = {
            "valid": False,
            "errors": errors,
            "error_message": "",
            "message": "",
            "connected": False,
            "reachable": None,
            "shape": None,
        }
        if isinstance(maze_matrix, np.ndarray):
            result["shape"] = list(maze_matrix.shape)
        if errors:
            return self._finish(result)

        maze = maze_matrix
        if np.count_nonzero(maze == 0) == 0:
            errors.append("maze contains no open cells (path cells)")
            return self._finish(result)

        regions = count_open_regions(maze)
        result["connected"] = regions == 1
        if regions > 1:
            errors.append(f"maze is disconnected: found {regions} separate open regions")

        start = end = None
        if start_point is not None:
            try:
                start = normalize_point(start_point, maze.shape, "start_point")
                if maze[start] != 0:
                    errors.append(f"start_point {list(start)} is a wall")
                    start = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = normalize_point(end_point, maze.shape, "end_point")
                if maze[end] != 0:
                    errors.append(f"end_point {list(end)} is a wall")
                    end = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))

        if start is not None and end is not None:
            reachable = end in reachable_cells(maze, start)
            result["reachable"] = reachable
            if not reachable:
                errors.append(
                    f"end_point {list(end)} is not reachable from start_point {list(start)}"
                )
        return self._finish(result)

    @staticmethod
    def _finish(result):
        errors = result["errors"]
        result["valid"] = not errors
        result["error_message"] = "; ".join(errors)
        result["message"] = "maze is valid" if not errors else "maze is invalid"
        return result
