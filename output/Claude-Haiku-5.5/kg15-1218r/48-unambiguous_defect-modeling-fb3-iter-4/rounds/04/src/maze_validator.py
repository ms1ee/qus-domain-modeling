"""Maze structure, point and connectivity validation."""

from collections import deque
from dataclasses import dataclass, field

import numpy as np

from algorithms.common import OPEN, WALL, neighbors_of, parse_point


@dataclass
class ValidationResult:
    """Outcome of a maze validation."""

    is_valid: bool = True
    error_messages: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def to_dict(self):
        """Return the result as a dictionary."""
        return {
            "valid": bool(self.is_valid),
            "is_valid": bool(self.is_valid),
            "error_messages": list(self.error_messages),
            "errors": list(self.error_messages),
            "warnings": list(self.warnings),
            "error": "; ".join(self.error_messages) if self.error_messages else None,
        }


def check_structure(maze_matrix):
    """Check the basic format of a maze matrix.

    A maze matrix must be a 2D integer (or boolean) array with values 0 or 1.
    Returns (array, errors). array is a uint8 numpy array when no errors
    were found, otherwise None.
    """
    if maze_matrix is None:
        return None, ["invalid maze format: maze matrix is None (no data provided)"]
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # numpy may raise various exceptions
        return None, [
            f"invalid maze format: maze matrix could not be converted to an array: {exc}"
        ]
    if arr.dtype == object:
        return None, [
            "invalid maze format: maze matrix contains non-numeric values "
            "or inconsistent row lengths (incorrect data type object)"
        ]
    if arr.dtype.kind not in "biu":
        return None, [
            f"invalid maze format: incorrect data type {arr.dtype}; maze matrix "
            "must be an integer array (uint8) with values 0 or 1"
        ]
    if arr.size == 0:
        return None, ["invalid maze format: maze matrix is empty (size 0)"]
    if arr.ndim != 2:
        return None, [
            f"invalid maze format: maze matrix must be 2-dimensional (2D array), "
            f"got {arr.ndim} dimension(s)"
        ]
    try:
        valid_values = bool(np.all((arr == 0) | (arr == 1)))
    except Exception:
        valid_values = False
    if not valid_values:
        return None, [
            "invalid maze format: maze matrix values must be only 0 (path) or 1 (wall); "
            "found other values"
        ]
    return arr.astype(np.uint8), []


def label_components(maze):
    """Label connected open regions. Returns (labels array, region count)."""
    rows, cols = maze.shape
    labels = np.zeros((rows, cols), dtype=np.int32)
    count = 0
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] != OPEN or labels[r, c] != 0:
                continue
            count += 1
            labels[r, c] = count
            queue = deque([(r, c)])
            while queue:
                cur = queue.popleft()
                for neighbor in neighbors_of(maze, cur):
                    if labels[neighbor] == 0:
                        labels[neighbor] = count
                        queue.append(neighbor)
    return labels, count


def count_components(maze):
    """Return the number of connected open regions in the maze."""
    return label_components(maze)[1]


def check_point(arr, point, name):
    """Validate a [row, col] point against a maze array.

    Returns (tuple_or_None, error_or_None, warning_or_None).
    Out-of-bounds or malformed points are errors; a point on a wall cell
    is reported as a warning.
    """
    try:
        row, col = parse_point(point, name)
    except (TypeError, ValueError) as exc:
        return None, f"invalid {name}: {exc}", None
    rows, cols = arr.shape
    if not (0 <= row < rows and 0 <= col < cols):
        return None, (
            f"invalid {name} {[row, col]}: out of bounds for maze of shape ({rows}, {cols})"
        ), None
    if arr[row, col] != OPEN:
        return (row, col), None, f"{name} {[row, col]} is a wall cell"
    return (row, col), None, None


class MazeValidator:
    """Validates maze matrices and optional start/end points.

    Format errors and out-of-bounds or malformed points make the maze invalid.
    Global disconnection and wall-cell points are reported as warnings.
    When both points are open cells and cannot reach each other, that is an error.
    """

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with keys:
          valid (bool), is_valid (bool), error_messages (list[str]),
          errors (list[str]), warnings (list[str]), error (str or None),
          connected (bool or None), open_region_count (int or None).
        Never raises for bad input; problems are reported in the result.
        """
        try:
            return self._validate(maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: validation must never crash
            return self._result([f"invalid maze: unexpected validation error: {exc}"], [], None)

    def _validate(self, maze_matrix, start_point, end_point):
        arr, errors = check_structure(maze_matrix)
        if errors:
            return self._result(errors, [], None)

        warnings = []
        start = end = None
        if start_point is not None:
            start, err, warn = check_point(arr, start_point, "start_point")
            if err:
                errors.append(err)
            if warn:
                warnings.append(warn)
        if end_point is not None:
            end, err, warn = check_point(arr, end_point, "end_point")
            if err:
                errors.append(err)
            if warn:
                warnings.append(warn)

        labels, count = label_components(arr)
        if count == 0:
            errors.append("invalid maze: maze has no open (path) cells")
        elif count > 1:
            warnings.append(
                f"maze is disconnected: found {count} separate open regions"
            )
            if (start is not None and end is not None
                    and arr[start] == OPEN and arr[end] == OPEN
                    and labels[start] != labels[end]):
                errors.append("invalid maze: end point is not reachable from start point")

        return self._result(errors, warnings, count)

    @staticmethod
    def _result(errors, warnings, region_count):
        result = ValidationResult(
            is_valid=not errors,
            error_messages=list(errors),
            warnings=list(warnings),
        )
        output = result.to_dict()
        output["open_region_count"] = region_count
        output["connected"] = (region_count == 1) if region_count is not None else None
        return output
