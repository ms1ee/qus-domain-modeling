"""Maze format, coordinate and connectivity validation.

``valid`` reflects format checks (type, integer dtype, dimensionality, value
range), the presence of at least one passage cell, and, when supplied, the
validity of the start/end coordinates and their reachability. Whole-maze
connectivity is reported through ``connected`` and ``warnings``.
"""

import numbers

import numpy as np

from algorithms.common import (
    bfs_distances,
    coerce_maze,
    in_bounds,
    is_connected,
    to_point,
)
from config import PASSAGE


def _is_number(value):
    """Return True for real numeric scalars (bool, int, float, numpy numbers)."""
    if isinstance(value, str):
        return False
    return isinstance(value, (bool, np.bool_, numbers.Real, np.number))


def _normalize_matrix(maze_matrix):
    """Validate type and convert to an integer-valued array before value checks.

    Rules:
      * None, non-numeric content and unconvertible objects are rejected.
      * Floating-point data types are rejected: the maze matrix must hold
        integer 0/1 values (dtype uint8 or another integer/bool type).
      * Object arrays are accepted only when every element is a real number
        and the values are integral.

    Raises:
        TypeError: for None, incorrect data types or non-numeric content.
        ValueError: for empty matrices, wrong dimensionality or invalid values.
    """
    if maze_matrix is None:
        raise TypeError("maze matrix cannot be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from exc

    if arr.dtype.kind == "O":
        if arr.size == 0:
            raise ValueError("maze matrix is empty")
        flat = arr.ravel().tolist()
        if not all(_is_number(x) for x in flat):
            raise TypeError("maze matrix contains non-numeric values (strings, None or other objects)")
        try:
            arr = arr.astype(np.float64)
        except (TypeError, ValueError) as exc:
            raise TypeError(f"maze matrix contains values that cannot be treated as numbers: {exc}") from exc

    if arr.dtype.kind == "f":
        raise TypeError(
            f"maze matrix has incorrect data type {arr.dtype}; expected an integer type (uint8) with values 0 and 1"
        )

    return coerce_maze(arr)


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
          * matrix is non-empty, 2-D, integer-typed and contains only 0 and 1 (errors)
          * the maze contains at least one passage cell (error)
          * start_point / end_point (if given) are in bounds and are passages (errors)
          * start_point and end_point are connected (error, if both given)
          * whole-maze connectivity (warning only)

        Returns:
            dict with keys valid (bool), errors (list[str]),
            error_message (str), message (str), error (str or None),
            warnings (list[str]), connected (bool or None), open_cells (int),
            wall_cells (int), shape (tuple or None).
        """
        try:
            maze = _normalize_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._result(
                errors=[str(exc)], warnings=[], connected=None,
                open_cells=0, wall_cells=0, shape=None,
            )

        errors = []
        warnings = []
        open_count = int(np.count_nonzero(maze == PASSAGE))
        wall_count = int(maze.size - open_count)
        connected = None

        if open_count == 0:
            errors.append("maze contains no passable cells (all values are walls)")
        else:
            first = tuple(int(x) for x in np.argwhere(maze == PASSAGE)[0])
            reachable = len(bfs_distances(maze, first))
            connected = is_connected(maze)
            if not connected:
                warnings.append(
                    f"maze is disconnected: {open_count - reachable} passable cell(s) "
                    f"cannot be reached from {list(first)}"
                )

        points = {}
        for name, value in (("start_point", start_point), ("end_point", end_point)):
            if value is None:
                continue
            try:
                p = to_point(value, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if not in_bounds(p, maze.shape):
                errors.append(f"{name} {list(p)} is out of bounds for maze of shape {maze.shape}")
            elif maze[p] != PASSAGE:
                errors.append(f"{name} {list(p)} is a wall")
            else:
                points[name] = p

        if "start_point" in points and "end_point" in points and open_count > 0:
            dist = bfs_distances(maze, points["start_point"])
            if points["end_point"] not in dist:
                errors.append(
                    f"no path exists between start_point {list(points['start_point'])} "
                    f"and end_point {list(points['end_point'])}"
                )

        return self._result(
            errors=errors,
            warnings=warnings,
            connected=connected,
            open_cells=open_count,
            wall_cells=wall_count,
            shape=tuple(maze.shape),
        )

    @staticmethod
    def _result(errors, warnings, connected, open_cells, wall_cells, shape):
        valid = len(errors) == 0
        messages = list(errors) + list(warnings)
        error_message = "; ".join(messages)
        if valid:
            message = "maze is valid" if not warnings else f"maze is valid with warnings: {error_message}"
        else:
            message = error_message
        return {
            "valid": valid,
            "errors": list(errors),
            "warnings": list(warnings),
            "error_message": error_message,
            "message": message,
            "error": (errors[0] if errors else None),
            "connected": connected,
            "open_cells": int(open_cells),
            "wall_cells": int(wall_cells),
            "shape": shape,
        }
