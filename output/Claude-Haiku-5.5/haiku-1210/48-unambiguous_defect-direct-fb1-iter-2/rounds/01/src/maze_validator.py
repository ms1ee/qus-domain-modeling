"""Maze format and connectivity validation."""

import numpy as np

from algorithms.common import PATH, as_maze, reachable_cells, to_point


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks: non-empty, 2-D, numeric, values only 0/1, optional points are
        in bounds and open, and connectivity (end reachable from start when both
        are given; otherwise all open cells connected to each other).

        Returns dict with valid (bool), errors (list[str]) and error_message (str).
        """
        try:
            maze = as_maze(maze_matrix)
        except ValueError as exc:
            return self._result([str(exc)])

        errors = []
        start = self._check_point(maze, start_point, "start_point", errors)
        end = self._check_point(maze, end_point, "end_point", errors)

        open_cells = np.argwhere(maze == PATH)
        if len(open_cells) == 0:
            errors.append("maze contains no open (path) cells")
            return self._result(errors)

        if start is not None and end is not None:
            if end not in reachable_cells(maze, start):
                errors.append(
                    f"end_point {list(end)} is not reachable from start_point {list(start)}"
                )
        else:
            reference = start if start is not None else (
                int(open_cells[0][0]), int(open_cells[0][1])
            )
            unreachable = len(open_cells) - len(reachable_cells(maze, reference))
            if unreachable > 0:
                errors.append(
                    f"maze is disconnected: {unreachable} open cell(s) cannot be reached "
                    f"from [{reference[0]}, {reference[1]}]"
                )
        return self._result(errors)

    @staticmethod
    def _check_point(maze, point, name, errors):
        if point is None:
            return None
        try:
            coord = to_point(point, maze.shape, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        if maze[coord] != PATH:
            errors.append(f"{name} {list(coord)} is a wall")
            return None
        return coord

    @staticmethod
    def _result(errors):
        message = "Maze is valid." if not errors else "; ".join(errors)
        return {"valid": not errors, "errors": list(errors), "error_message": "" if not errors else message}
