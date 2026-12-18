"""Maze format and solvability validation."""

from __future__ import annotations

import numpy as np

from algorithms.base_solver import is_reachable, normalize_point


class MazeValidator:
    """Check a maze matrix for format errors and start/end reachability."""

    def __init__(self) -> None:
        self.validation_rules = [
            "type",
            "non_empty",
            "dimensionality",
            "dtype",
            "value_range",
            "start_point",
            "end_point",
            "reachability",
        ]

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate a maze.

        Returns:
            dict with keys:
                valid (bool): True when no errors were found.
                error_messages (list[str]): descriptions of every error found.
        """
        errors = []
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return self._result(errors)
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
            return self._result(errors)

        shape_ok = maze_matrix.ndim == 2
        if not shape_ok:
            errors.append(
                f"incorrect shape {maze_matrix.shape}: maze_matrix must be 2-dimensional"
            )

        dtype_ok = np.issubdtype(maze_matrix.dtype, np.integer)
        if not dtype_ok:
            errors.append(
                f"incorrect data type {maze_matrix.dtype}: maze_matrix must have an integer dtype"
            )

        values_ok = True
        if maze_matrix.dtype.kind in "biuf":
            invalid = ~np.isin(maze_matrix, [0, 1])
            if np.any(invalid):
                values_ok = False
                sample = sorted({float(v) for v in np.unique(maze_matrix[invalid])})[:5]
                errors.append(
                    f"maze_matrix contains values other than 0 and 1, e.g. {sample}"
                )
        else:
            values_ok = False
            errors.append("maze_matrix values are not numeric")

        start = end = None
        rows, cols = maze_matrix.shape if shape_ok else (0, 0)
        for name, raw in (("start_point", start_point), ("end_point", end_point)):
            if raw is None:
                continue
            point = normalize_point(raw)
            if point is None:
                errors.append(f"{name} must be a [row, column] pair of integers")
                continue
            if not shape_ok:
                continue
            if not (0 <= point[0] < rows and 0 <= point[1] < cols):
                errors.append(
                    f"{name} {list(point)} is out of bounds for maze of shape {(rows, cols)}"
                )
                continue
            if values_ok and maze_matrix[point] != 0:
                errors.append(f"{name} {list(point)} is on a wall")
                continue
            if name == "start_point":
                start = point
            else:
                end = point

        if (
            shape_ok
            and values_ok
            and start is not None
            and end is not None
            and not is_reachable(maze_matrix == 0, start, end)
        ):
            errors.append(
                f"end_point {list(end)} is not reachable from start_point {list(start)}"
            )

        return self._result(errors)

    @staticmethod
    def _result(errors) -> dict:
        return {"valid": not errors, "error_messages": list(errors)}
