"""Maze validation: format checks, bounds checks, and start/end reachability."""

from collections import deque

import numpy as np

from grid_utils import (
    coerce_matrix,
    count_components,
    neighbors,
    normalize_coordinate,
)


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates.

    Format rules: the matrix must be a numpy.ndarray with an integer (or
    boolean) dtype, be 2-D and non-empty, and contain only the values 0
    (open) and 1 (wall). Coordinate rules: start/end must be [row, column]
    integer pairs inside the maze on open cells. When both are given they
    must be connected by an open path. The `connected` key reports whether
    all open cells form one region and is informational only.
    """

    def __init__(self, strict_mode=False):
        self.strict_mode = bool(strict_mode)

    def check_format(self, maze_matrix):
        """Return a list of format error messages (empty when the format is valid)."""
        if not isinstance(maze_matrix, np.ndarray):
            return [
                "maze matrix must be a numpy.ndarray, got "
                f"{type(maze_matrix).__name__}"
            ]
        if maze_matrix.dtype.kind not in "biu":
            return [
                "maze matrix has an incorrect data type "
                f"{maze_matrix.dtype}; an integer dtype (e.g. uint8) is required"
            ]
        try:
            coerce_matrix(maze_matrix)
        except ValueError as exc:
            return [str(exc)]
        return []

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with:
          valid (bool): True when no errors were found.
          is_valid (bool): same value as valid.
          status (str): "success" or "failure".
          message (str): summary of the validation result.
          error (str): first error message, or "" when valid.
          error_messages (list[str]): descriptions of every problem found.
          errors (list[str]): same as error_messages.
          connected (bool or None): whether all open cells form one region
                                    (None when the format is invalid).
        """
        errors = self.check_format(maze_matrix)
        if errors:
            return self._result(errors, None)

        open_mask = maze_matrix == 0
        connected = count_components(open_mask) == 1

        points = {}
        for label, point in (("start point", start_point), ("end point", end_point)):
            if point is None:
                continue
            try:
                position = normalize_coordinate(point, maze_matrix.shape, label)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if not open_mask[position]:
                errors.append(f"{label} [{position[0]}, {position[1]}] is a wall")
            else:
                points[label] = position

        if (
            not errors
            and start_point is not None
            and end_point is not None
            and "start point" in points
            and "end point" in points
        ):
            if not _reachable(open_mask, points["start point"], points["end point"]):
                errors.append(
                    "no open path connects the start point and end point (maze is disconnected)"
                )

        return self._result(errors, connected)

    @staticmethod
    def _result(errors, connected):
        valid = not errors
        return {
            "valid": valid,
            "is_valid": valid,
            "status": "success" if valid else "failure",
            "message": "maze is valid" if valid else f"maze validation failed with {len(errors)} error(s)",
            "error": "" if valid else errors[0],
            "error_messages": list(errors),
            "errors": list(errors),
            "connected": connected,
        }


def _reachable(open_mask, start, end):
    """True when end can be reached from start through open cells."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            return True
        for nb in neighbors(open_mask, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return False
