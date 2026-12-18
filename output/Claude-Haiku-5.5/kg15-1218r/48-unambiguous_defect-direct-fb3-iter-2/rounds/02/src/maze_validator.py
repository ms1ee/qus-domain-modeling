"""Maze validation: format checks, boundary checks and connectivity checks."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from config import PATH, WALL
from utils.grid import (
    bfs_distances,
    coerce_maze,
    count_components,
    in_bounds,
    normalize_point,
)


def _result(valid: bool, errors: List[str], shape: Optional[tuple]) -> Dict[str, Any]:
    """Build the validation result dictionary.

    Keys:
        valid: True when no errors were found.
        errors: list of error descriptions (empty when valid).
        error: first error description, or None when valid.
        error_message: all error descriptions joined by "; ", or None when valid.
        message: human-readable summary.
        shape: (rows, cols) or None when the matrix could not be read.
    """
    error_message = None if valid else "; ".join(errors)
    return {
        "valid": valid,
        "errors": errors,
        "error": None if valid else errors[0],
        "error_message": error_message,
        "message": "maze is valid" if valid else error_message,
        "shape": shape,
    }


def _format_errors(maze_matrix: Any) -> List[str]:
    """Strict format checks required for a maze matrix.

    The maze must be a numpy.ndarray with an integer dtype (e.g. uint8),
    two-dimensional, non-empty, and contain only the values 0 and 1.
    """
    if maze_matrix is None:
        return ["maze matrix is None"]
    if not isinstance(maze_matrix, np.ndarray):
        return [
            "incorrect data type: maze matrix must be a numpy.ndarray, "
            f"got {type(maze_matrix).__name__}"
        ]
    if maze_matrix.dtype.kind not in "iu":
        return [
            "incorrect data type: maze matrix must have an integer dtype "
            f"(e.g. uint8), got {maze_matrix.dtype}"
        ]
    return []


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix: Any, start_point: Any = None,
                 end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze.

        Checks performed:
          - matrix is a numpy.ndarray with an integer dtype
          - matrix is not empty, 2-dimensional and contains only 0 and 1
          - optional start/end are [row, col] integers, inside bounds and open
          - all open cells form a single connected region
          - start and end are connected (when both are given)

        Returns:
            dict with keys: valid (bool), errors (list[str]), error (str or None),
            error_message (str or None), message (str), shape.
        """
        format_errors = _format_errors(maze_matrix)
        if format_errors:
            return _result(False, format_errors, None)

        maze, err = coerce_maze(maze_matrix)
        if err is not None:
            return _result(False, [err], None)

        errors: List[str] = []
        rows, cols = maze.shape
        start: Optional[List[int]] = None
        end: Optional[List[int]] = None

        for label, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                parsed = normalize_point(point, label)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if not in_bounds(parsed, maze.shape):
                errors.append(
                    f"{label} {parsed} is out of bounds for maze shape {rows}x{cols}"
                )
                continue
            if maze[parsed[0], parsed[1]] == WALL:
                errors.append(f"{label} {parsed} is a wall cell")
                continue
            if label == "start_point":
                start = parsed
            else:
                end = parsed

        open_cells = int(np.count_nonzero(maze == PATH))
        if open_cells == 0:
            errors.append("maze contains no open path cells")
        else:
            components = count_components(maze)
            if components > 1:
                errors.append(
                    f"maze is disconnected: found {components} separate open regions"
                )
            if start is not None and end is not None:
                reachable = bfs_distances(maze, (start[0], start[1]))
                if (end[0], end[1]) not in reachable:
                    errors.append("no path exists between start_point and end_point")

        return _result(not errors, errors, (rows, cols))
