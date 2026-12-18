"""Maze validation: format checks, point checks and connectivity checks."""

from collections import deque

import numpy as np

from algorithms.base import NEIGHBOR_OFFSETS, OPEN


class MazeValidator:
    """Validates maze matrices and optional start/end points.

    validate(...) returns a dict:
        valid (bool), error_messages (list[str])
    """

    def __init__(self, check_connectivity=True):
        self.check_connectivity = check_connectivity

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        if maze_matrix is None:
            return self._result(["maze matrix is None"])
        try:
            maze = np.asarray(maze_matrix)
        except Exception as exc:  # ragged or otherwise unconvertible input
            return self._result([f"maze matrix cannot be converted to an array: {exc}"])
        if maze.size == 0:
            return self._result(["maze matrix is empty"])
        if maze.ndim != 2:
            return self._result([f"maze matrix must be 2-dimensional, got {maze.ndim} dimension(s)"])
        if not (np.issubdtype(maze.dtype, np.number) or maze.dtype == np.bool_):
            return self._result([f"maze matrix must be numeric, got dtype {maze.dtype}"])
        if not np.all((maze == 0) | (maze == 1)):
            return self._result(["maze matrix must contain only 0 (path) and 1 (wall) values"])
        if not np.any(maze == OPEN):
            return self._result(["maze matrix contains no open cells"])

        errors = []
        start, err = self._parse_point(start_point, maze.shape, "start point")
        if err:
            errors.append(err)
        end, err = self._parse_point(end_point, maze.shape, "end point")
        if err:
            errors.append(err)
        if errors:
            return self._result(errors)

        if start is not None and maze[start] != OPEN:
            errors.append(f"start point {list(start)} is a wall")
        if end is not None and maze[end] != OPEN:
            errors.append(f"end point {list(end)} is a wall")
        if errors:
            return self._result(errors)

        if self.check_connectivity:
            errors.extend(self._check_connectivity(maze, start, end))
        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {"valid": not errors, "error_messages": list(errors)}

    @staticmethod
    def _parse_point(point, shape, name):
        if point is None:
            return None, None
        try:
            seq = list(point)
        except TypeError:
            return None, f"{name} must be a sequence [row, col]"
        if len(seq) != 2:
            return None, f"{name} must have exactly two coordinates [row, col], got {len(seq)}"
        for value in seq:
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
                return None, f"{name} coordinates must be integers, got {value!r}"
        r, c = int(seq[0]), int(seq[1])
        if not (0 <= r < shape[0] and 0 <= c < shape[1]):
            return None, f"{name} [{r}, {c}] is out of bounds for maze of shape {tuple(shape)}"
        return (r, c), None

    def _check_connectivity(self, maze, start, end):
        if start is not None and end is not None:
            reach = self._reachable(maze, start)
            if end not in reach:
                return [f"no path exists between start {list(start)} and end {list(end)}: maze is disconnected"]
            return []
        open_cells = np.argwhere(maze == OPEN)
        anchor = start if start is not None else end
        if anchor is None:
            anchor = (int(open_cells[0][0]), int(open_cells[0][1]))
        reach = self._reachable(maze, anchor)
        unreachable = len(open_cells) - len(reach)
        if unreachable > 0:
            return [f"maze is disconnected: {unreachable} open cell(s) cannot be reached from {list(anchor)}"]
        return []

    @staticmethod
    def _reachable(maze, anchor):
        seen = {anchor}
        queue = deque([anchor])
        rows, cols = maze.shape
        while queue:
            r, c = queue.popleft()
            for dr, dc in NEIGHBOR_OFFSETS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == OPEN and (nr, nc) not in seen:
                    seen.add((nr, nc))
                    queue.append((nr, nc))
        return seen
