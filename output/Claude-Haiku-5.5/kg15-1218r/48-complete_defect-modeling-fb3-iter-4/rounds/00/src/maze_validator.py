"""Maze validation: format checks, bounds checks, and connectivity checks."""

import numpy as np

from grid_utils import coerce_matrix, count_components, normalize_coordinate


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def __init__(self, strict_mode=False):
        self.strict_mode = bool(strict_mode)

    def check_format(self, maze_matrix):
        """Return a list of format error messages (empty when the format is valid)."""
        try:
            arr = coerce_matrix(maze_matrix)
        except ValueError as exc:
            return [str(exc)]
        if self.strict_mode and arr.dtype.kind not in "biu":
            return [f"strict mode requires integer or boolean dtype, got {arr.dtype}"]
        return []

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with:
          valid (bool): True when no errors were found.
          error_messages (list[str]): descriptions of every problem found.
        """
        errors = self.check_format(maze_matrix)
        if errors:
            return self._result(errors)

        arr = np.asarray(maze_matrix)
        open_mask = arr == 0
        n_open = int(np.count_nonzero(open_mask))
        if n_open == 0:
            errors.append("maze contains no open cells (all walls)")
        else:
            components = count_components(open_mask)
            if components > 1:
                errors.append(
                    f"maze is disconnected: open cells form {components} separate regions"
                )

        for label, point in (("start point", start_point), ("end point", end_point)):
            if point is None:
                continue
            try:
                position = normalize_coordinate(point, arr.shape, label)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if not open_mask[position]:
                errors.append(f"{label} [{position[0]}, {position[1]}] is a wall")

        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {"valid": not errors, "error_messages": list(errors)}
