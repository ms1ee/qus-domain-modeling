"""Maze matrix and coordinate validation.

``validate`` separates two concerns:

* Format validation (structure, integer dtype, values 0/1, endpoint format,
  bounds and openness). Failures here make ``valid`` False.
* Connectivity analysis. The result is reported via ``connected`` and
  ``region_count``; a disconnected maze produces a warning. Only when both
  endpoints are supplied and cannot reach each other is ``valid`` False.

The result dictionary always contains ``valid``, ``errors`` (list),
``error_message`` (joined string), ``error`` (None when valid, otherwise the
same string) and ``message`` (a human-readable summary).
"""

from collections import deque

import numpy as np

from algorithms.common import DIRECTIONS, normalize_point
from config import OPEN_VALUE, WALL_VALUE


class MazeValidator:
    """Validates maze matrices, endpoints and connectivity."""

    def check_inputs(self, maze_matrix, start_point=None, end_point=None):
        """Check format, value range and optional endpoints.

        Maze matrices must have an integer dtype (the generators produce
        uint8) and contain only the values 0 (open) and 1 (wall).

        Returns:
            tuple ``(array_or_None, errors)`` where ``errors`` is a list of
            human-readable error strings. ``array`` is None when the matrix
            structure itself is unusable.
        """
        errors = []
        if maze_matrix is None:
            return None, ["maze matrix is None"]
        if not isinstance(maze_matrix, (np.ndarray, list, tuple)):
            return None, [
                "invalid data type: maze matrix must be a numpy.ndarray or list, "
                f"got {type(maze_matrix).__name__}"
            ]
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            return None, [f"maze matrix cannot be converted to an array (invalid structure): {exc}"]
        if arr.size == 0:
            return None, ["maze matrix is empty"]
        if arr.ndim != 2:
            return None, [f"maze matrix must be 2-D, got a {arr.ndim}-D array"]
        if arr.dtype.kind not in "iu":
            return None, [
                f"incorrect data type {arr.dtype}: maze matrix must be an integer "
                "array (uint8) with values 0 or 1; non-numeric or non-integer "
                "maze values are not allowed"
            ]

        invalid_mask = ~np.isin(arr, (WALL_VALUE, OPEN_VALUE))
        if np.any(invalid_mask):
            bad = np.unique(arr[invalid_mask])[:5].tolist()
            errors.append(f"maze values must be 0 or 1; found invalid values {bad}")

        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                r, c = normalize_point(point, name)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if not (0 <= r < arr.shape[0] and 0 <= c < arr.shape[1]):
                errors.append(
                    f"{name} [{r}, {c}] is out of bounds for maze shape {arr.shape}"
                )
            elif arr[r, c] != OPEN_VALUE:
                errors.append(f"{name} [{r}, {c}] is a wall")
        return arr, errors

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with ``valid`` (bool), ``errors`` (list of str),
            ``warnings`` (list of str), ``error_message`` (joined errors),
            ``error`` (None if valid, else the same joined message),
            ``message`` (summary text), ``connected`` (bool) and
            ``region_count`` (int).
        """
        result = {
            "valid": False,
            "errors": [],
            "warnings": [],
            "error_message": "",
            "error": None,
            "message": "",
            "connected": False,
            "region_count": 0,
        }
        errors = result["errors"]
        warnings = result["warnings"]
        try:
            arr, input_errors = self.check_inputs(maze_matrix, start_point, end_point)
            errors.extend(input_errors)
            if arr is not None and bool(np.all(np.isin(arr, (WALL_VALUE, OPEN_VALUE)))):
                labels, regions = self.label_regions(arr)
                result["region_count"] = int(regions)
                if regions == 0:
                    warnings.append("maze contains no open cells")
                elif regions == 1:
                    result["connected"] = True
                else:
                    warnings.append(
                        f"maze is disconnected: open cells form {regions} separate regions"
                    )
                point_errors = [e for e in input_errors if "_point" in e]
                if (
                    regions > 1
                    and start_point is not None
                    and end_point is not None
                    and not point_errors
                ):
                    s = normalize_point(start_point, "start_point")
                    e = normalize_point(end_point, "end_point")
                    if labels[s[0], s[1]] != labels[e[0], e[1]]:
                        errors.append("start_point and end_point are not connected")
        except Exception as exc:  # defensive: validation must never crash
            errors.append(f"unexpected validation error: {exc}")

        result["valid"] = not errors
        result["error_message"] = "; ".join(errors)
        result["error"] = None if result["valid"] else result["error_message"]
        if result["valid"]:
            result["message"] = "maze format is valid"
        else:
            result["message"] = f"maze validation failed: {result['error_message']}"
        return result

    @staticmethod
    def label_regions(maze):
        """Label connected open regions.

        Returns:
            tuple ``(labels, count)`` where ``labels`` is an int64 array with
            -1 for walls and region indices for open cells.
        """
        maze = np.asarray(maze)
        rows, cols = maze.shape
        labels = np.full((rows, cols), -1, dtype=np.int64)
        current = 0
        for r in range(rows):
            for c in range(cols):
                if maze[r, c] == OPEN_VALUE and labels[r, c] == -1:
                    labels[r, c] = current
                    queue = deque([(r, c)])
                    while queue:
                        cr, cc = queue.popleft()
                        for dr, dc in DIRECTIONS:
                            nr, nc = cr + dr, cc + dc
                            if (
                                0 <= nr < rows
                                and 0 <= nc < cols
                                and maze[nr, nc] == OPEN_VALUE
                                and labels[nr, nc] == -1
                            ):
                                labels[nr, nc] = current
                                queue.append((nr, nc))
                    current += 1
        return labels, current
