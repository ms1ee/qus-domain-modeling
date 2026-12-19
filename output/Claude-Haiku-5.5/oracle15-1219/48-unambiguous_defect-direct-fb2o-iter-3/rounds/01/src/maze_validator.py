"""Maze format, bounds, and connectivity validation."""

import numbers
from collections import deque

import numpy as np

from config import DIRECTIONS, PATH, WALL


def _is_int(value):
    return isinstance(value, numbers.Integral) and not isinstance(value, bool)


def count_open_components(maze):
    """Count connected regions of open (path) cells in a 2D maze matrix."""
    mask = np.asarray(maze).astype(np.uint8) == PATH
    height, width = mask.shape
    seen = np.zeros((height, width), dtype=bool)
    components = 0
    for r0 in range(height):
        for c0 in range(width):
            if not mask[r0, c0] or seen[r0, c0]:
                continue
            components += 1
            seen[r0, c0] = True
            queue = deque([(r0, c0)])
            while queue:
                row, col = queue.popleft()
                for d_row, d_col in DIRECTIONS:
                    n_row, n_col = row + d_row, col + d_col
                    if 0 <= n_row < height and 0 <= n_col < width and mask[n_row, n_col] and not seen[n_row, n_col]:
                        seen[n_row, n_col] = True
                        queue.append((n_row, n_col))
    return components


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate_format(self, maze_matrix, start_point=None, end_point=None):
        """Check type, structure, dtype, values and (optionally) start/end points. No connectivity check.

        Accepted: a non-empty 2D numpy array (or convertible) with an integer or boolean
        dtype (uint8 is the canonical format) whose values are only 0 (path) or 1 (wall).
        Floats, strings, objects and other non-integer dtypes are rejected as incorrect data types.
        """
        errors = []
        arr = None
        if maze_matrix is None:
            errors.append("maze matrix is None")
        else:
            try:
                arr = np.asarray(maze_matrix)
            except Exception as exc:  # pragma: no cover - defensive
                errors.append(f"maze matrix cannot be converted to an array: {exc}")
                arr = None

        if arr is not None:
            if arr.size == 0:
                errors.append("maze matrix is empty")
                arr = None
            elif arr.ndim != 2:
                errors.append(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
                arr = None
            elif arr.dtype == object or arr.dtype.kind in "USVOM":
                errors.append(f"maze matrix contains non-numeric data (incorrect data type {arr.dtype})")
                arr = None
            elif arr.dtype.kind not in "biu":
                errors.append(
                    f"incorrect data type {arr.dtype} for maze matrix; "
                    "expected an integer dtype (uint8) with values 0 and 1"
                )
                arr = None
            elif not np.all(np.isin(arr, (PATH, WALL))):
                bad = np.unique(arr[~np.isin(arr, (PATH, WALL))])[:5]
                errors.append(
                    "maze matrix may only contain 0 (path) and 1 (wall); "
                    f"found invalid values {bad.tolist()}"
                )

        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            error = self._check_point(point, name, arr)
            if error:
                errors.append(error)

        return self._result(errors)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Full validation: format checks plus connectivity of all open cells."""
        result = self.validate_format(maze_matrix, start_point, end_point)
        errors = list(result["errors"])
        components = None
        if not errors:
            arr = np.asarray(maze_matrix).astype(np.uint8)
            if int(np.count_nonzero(arr == PATH)) == 0:
                errors.append("maze has no open (path) cells")
            else:
                components = count_open_components(arr)
                if components > 1:
                    errors.append(
                        f"maze is disconnected: open cells form {components} separate regions"
                    )
        return self._result(errors, components=components)

    @staticmethod
    def _check_point(point, name, arr):
        if isinstance(point, np.ndarray):
            seq = point.tolist()
        elif isinstance(point, (list, tuple)):
            seq = list(point)
        else:
            return f"{name} must be a [row, column] list, tuple or ndarray"
        if len(seq) != 2:
            return f"{name} must have exactly two coordinates [row, column], got {len(seq)}"
        if not all(_is_int(x) for x in seq):
            return f"{name} coordinates must be integers, got {seq}"
        if arr is None:
            return None
        row, col = int(seq[0]), int(seq[1])
        height, width = arr.shape
        if not (0 <= row < height and 0 <= col < width):
            return f"{name} {[row, col]} is out of bounds for maze of shape {height}x{width}"
        if arr[row, col] != PATH:
            return f"{name} {[row, col]} is a wall cell"
        return None

    @staticmethod
    def _result(errors, **extra):
        result = {
            "valid": not errors,
            "errors": errors,
            "message": "Maze is valid" if not errors else "; ".join(errors),
        }
        result.update(extra)
        return result
