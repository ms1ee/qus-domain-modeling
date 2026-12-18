"""Maze validation: format checks, endpoint checks and connectivity checks."""

import numpy as np

from algorithms._common import (
    count_components,
    free_mask,
    normalize_point,
    reachable_from,
)


class MazeValidator:
    """Validates maze matrices.

    Format checks always run: the input must be a non-empty 2D integer array
    whose values are only 0 (path) or 1 (wall). Endpoint checks run for any
    given start/end points, including reachability between them. When
    strict_mode is True, the validator also requires all open cells to form a
    single connected region.
    """

    def __init__(self, strict_mode=False):
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns dict with keys: valid (bool), is_valid (bool, alias of valid),
        errors (list[str]), error_messages (same list), shape.
        """
        errors = []
        grid = None
        shape = None

        if maze_matrix is None:
            errors.append("Format error: maze_matrix must not be None")
        else:
            try:
                arr = np.asarray(maze_matrix)
            except Exception as exc:  # noqa: BLE001
                arr = None
                errors.append(
                    f"Format error: maze_matrix cannot be converted to a numeric array: {exc}")
            if arr is not None:
                shape = list(arr.shape)
                if arr.size == 0:
                    errors.append("Format error: maze_matrix is empty")
                elif arr.ndim != 2:
                    errors.append(
                        f"Format error: maze_matrix must be 2-dimensional, "
                        f"got {arr.ndim} dimension(s)")
                elif arr.dtype.kind not in "iu":
                    errors.append(
                        f"Format error: incorrect data type {arr.dtype}; maze_matrix "
                        f"must be a numeric integer array with values 0 and 1")
                else:
                    invalid = ~np.isin(arr, (0, 1))
                    if invalid.any():
                        errors.append(
                            f"Format error: maze_matrix contains "
                            f"{int(np.count_nonzero(invalid))} value(s) other than "
                            f"0 (path) and 1 (wall)")
                    else:
                        grid = arr.astype(np.uint8)

        start = end = None
        if grid is not None:
            if start_point is not None:
                start = self._check_point(grid, start_point, "start_point", errors)
            if end_point is not None:
                end = self._check_point(grid, end_point, "end_point", errors)

            free = free_mask(grid)
            if not any(any(row) for row in free):
                errors.append("Format error: maze contains no open path cells")
            elif self.strict_mode:
                components = count_components(free)
                if components > 1:
                    errors.append(
                        f"Connectivity error: maze is disconnected: open cells form "
                        f"{components} separate regions")

            if start is not None and end is not None:
                if end not in reachable_from(free, start):
                    errors.append(
                        "Connectivity error: end_point is not reachable from start_point")

        is_valid = not errors
        return {
            "valid": is_valid,
            "is_valid": is_valid,
            "errors": errors,
            "error_messages": errors,
            "shape": shape,
        }

    @staticmethod
    def _check_point(grid, point, name, errors):
        try:
            p = normalize_point(point, name)
        except ValueError as exc:
            errors.append(f"Format error: {exc}")
            return None
        rows, cols = grid.shape
        if not (0 <= p[0] < rows and 0 <= p[1] < cols):
            errors.append(
                f"Format error: {name} {list(p)} is out of bounds for maze of shape "
                f"{rows}x{cols}")
            return None
        if grid[p[0], p[1]] != 0:
            errors.append(f"Format error: {name} {list(p)} is a wall, not a path cell")
            return None
        return p
