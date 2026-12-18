"""Maze format, coordinate and connectivity validation."""

from algorithms.common import (
    bfs_order,
    is_fully_connected,
    parse_point,
    to_matrix,
)


class MazeValidator:
    """Validate maze matrices and optional start/end coordinates.

    Attributes:
        strict_mode: if True, the outer border must consist of walls.
    """

    def __init__(self, strict_mode=False):
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with keys:
                valid (bool) / is_valid (bool): True when no errors were found.
                errors (list[str]) / error_messages (list[str]): clear error
                    descriptions (empty if valid).
                maze_shape (list[int] or None)
                open_cells (int or None)
                fully_connected (bool or None)
        """
        errors = []
        try:
            matrix = to_matrix(maze_matrix)
        except ValueError as exc:
            errors.append(f"invalid maze matrix: {exc}")
            return self._result(errors, None, None, None)

        rows, cols = matrix.shape
        open_count = int((matrix == 0).sum())

        if self.strict_mode:
            border_open = bool(
                (matrix[0, :] == 0).any()
                or (matrix[-1, :] == 0).any()
                or (matrix[:, 0] == 0).any()
                or (matrix[:, -1] == 0).any()
            )
            if border_open:
                errors.append("strict mode: outer border cells must all be walls")

        if open_count == 0:
            errors.append("maze has no open cells")
        fully_connected = is_fully_connected(matrix) if open_count > 0 else False
        if open_count > 0 and not fully_connected:
            errors.append("maze is not fully connected: some open cells are unreachable")

        start = None
        end = None
        if start_point is not None:
            try:
                start = parse_point(start_point, rows, cols, "start_point")
                if matrix[start] == 1:
                    errors.append(f"start_point {list(start)} is a wall")
                    start = None
            except ValueError as exc:
                errors.append(str(exc))
                start = None
        if end_point is not None:
            try:
                end = parse_point(end_point, rows, cols, "end_point")
                if matrix[end] == 1:
                    errors.append(f"end_point {list(end)} is a wall")
                    end = None
            except ValueError as exc:
                errors.append(str(exc))
                end = None

        if start is not None and end is not None:
            reachable = set(bfs_order(matrix, start))
            if end not in reachable:
                errors.append(
                    f"no path exists between start_point {list(start)} and end_point {list(end)}"
                )

        return self._result(errors, (rows, cols), open_count, fully_connected)

    @staticmethod
    def _result(errors, shape, open_count, fully_connected):
        return {
            "valid": not errors,
            "is_valid": not errors,
            "errors": list(errors),
            "error_messages": list(errors),
            "maze_shape": list(shape) if shape is not None else None,
            "open_cells": open_count,
            "fully_connected": fully_connected,
        }
