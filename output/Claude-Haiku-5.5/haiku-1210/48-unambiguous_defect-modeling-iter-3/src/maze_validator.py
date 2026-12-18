"""Maze validation: format, start/end positions and connectivity."""

import numpy as np

from algorithms.common import (OPEN, WALL, count_open_components, parse_point,
                               validate_matrix)


class MazeValidator:
    """Validate maze matrices.

    Attributes:
        strict_mode: when True, also require odd dimensions and a solid
            border of walls (the layout produced by the generators).
    """

    def __init__(self, strict_mode=False):
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with valid (bool), errors (list[str]) and error_messages
            (same list as errors).
        """
        try:
            arr, matrix_errors = validate_matrix(maze_matrix)
            if matrix_errors:
                return self._result(matrix_errors)

            errors = []
            rows, cols = arr.shape
            if self.strict_mode:
                if rows % 2 == 0 or cols % 2 == 0:
                    errors.append("strict mode: maze dimensions must be odd")
                border_walls = (np.all(arr[0, :] == WALL) and np.all(arr[-1, :] == WALL)
                                and np.all(arr[:, 0] == WALL) and np.all(arr[:, -1] == WALL))
                if not border_walls:
                    errors.append("strict mode: maze border must consist of walls")

            start = end = None
            if start_point is not None:
                start, err = parse_point(start_point, arr.shape, "start_point")
                if err:
                    errors.append(err)
                elif arr[start] != OPEN:
                    errors.append(f"start_point {list(start)} is a wall")
            if end_point is not None:
                end, err = parse_point(end_point, arr.shape, "end_point")
                if err:
                    errors.append(err)
                elif arr[end] != OPEN:
                    errors.append(f"end_point {list(end)} is a wall")

            if not np.any(arr == OPEN):
                errors.append("maze contains no open cells")
            else:
                components = count_open_components(arr)
                if components > 1:
                    errors.append(f"maze is disconnected: found {components} separate "
                                  "open regions")
            return self._result(errors)
        except Exception as exc:  # defensive: never crash the caller
            return self._result([f"unexpected validation error: {exc}"])

    @staticmethod
    def _result(errors):
        return {
            "valid": len(errors) == 0,
            "errors": list(errors),
            "error_messages": list(errors),
        }
