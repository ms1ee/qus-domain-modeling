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

    def to_dict(self):
        """Return the result as a dictionary."""
        return {
            "valid": bool(self.is_valid),
            "is_valid": bool(self.is_valid),
            "error_messages": list(self.error_messages),
            "error": "; ".join(self.error_messages) if self.error_messages else None,
        }


def check_structure(maze_matrix):
    """Check the basic format of a maze matrix.

    Returns (array, errors). array is a uint8 numpy array when no errors
    were found, otherwise None.
    """
    if maze_matrix is None:
        return None, ["maze matrix is None"]
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # numpy may raise various exceptions
        return None, [f"maze matrix could not be converted to an array: {exc}"]
    if arr.dtype == object:
        return None, ["maze matrix contains non-numeric values or inconsistent row lengths"]
    if arr.dtype.kind not in "biuf":
        return None, [f"maze matrix must be numeric, got dtype {arr.dtype}"]
    if arr.size == 0:
        return None, ["maze matrix is empty"]
    if arr.ndim != 2:
        return None, [f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)"]
    if not np.all((arr == 0) | (arr == 1)):
        return None, ["maze matrix values must be only 0 (path) or 1 (wall)"]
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

    Returns (tuple_or_None, error_or_None).
    """
    try:
        row, col = parse_point(point, name)
    except (TypeError, ValueError) as exc:
        return None, str(exc)
    rows, cols = arr.shape
    if not (0 <= row < rows and 0 <= col < cols):
        return None, f"{name} {[row, col]} is out of bounds for maze of shape ({rows}, {cols})"
    if arr[row, col] != OPEN:
        return None, f"{name} {[row, col]} is a wall cell"
    return (row, col), None


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with keys:
          valid (bool), is_valid (bool), error_messages (list[str]),
          error (str or None), open_region_count (int or None).
        """
        arr, errors = check_structure(maze_matrix)
        if errors:
            return self._result(errors, None)

        start = end = None
        if start_point is not None:
            start, err = check_point(arr, start_point, "start_point")
            if err:
                errors.append(err)
        if end_point is not None:
            end, err = check_point(arr, end_point, "end_point")
            if err:
                errors.append(err)

        labels, count = label_components(arr)
        if count == 0:
            errors.append("maze has no open (path) cells")
        elif count > 1:
            errors.append(f"maze is disconnected: found {count} separate open regions")
            if start is not None and end is not None:
                if labels[start] != labels[end]:
                    errors.append("end point is not reachable from start point")

        return self._result(errors, count)

    @staticmethod
    def _result(errors, region_count):
        result = ValidationResult(is_valid=not errors, error_messages=list(errors))
        output = result.to_dict()
        output["open_region_count"] = region_count
        return output
