"""Maze matrix format and reachability validation."""

from collections import deque

import numpy as np

from algorithms.common import is_inside, open_neighbors, parse_point
from config import PATH_VALUE


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with:
                valid (bool), errors (list[str]), error_message (str, '' if valid)
        """
        errors = []
        if not isinstance(maze_matrix, np.ndarray):
            errors.append("maze_matrix must be a numpy.ndarray, got "
                          f"{type(maze_matrix).__name__}")
            return self._build_report(errors)
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
            return self._build_report(errors)

        shape_ok = maze_matrix.ndim == 2
        if not shape_ok:
            errors.append("maze_matrix must be 2-dimensional, got "
                          f"{maze_matrix.ndim} dimension(s) with shape {maze_matrix.shape}")
        if not np.issubdtype(maze_matrix.dtype, np.integer):
            errors.append("maze_matrix must have an integer data type (e.g. uint8), "
                          f"got {maze_matrix.dtype}")
        if np.issubdtype(maze_matrix.dtype, np.number):
            invalid = ~((maze_matrix == 0) | (maze_matrix == 1))
            invalid_count = int(np.count_nonzero(invalid))
            if invalid_count:
                examples = np.unique(maze_matrix[invalid])[:5].tolist()
                errors.append(f"maze_matrix contains {invalid_count} value(s) other than 0 "
                              f"and 1 (examples: {examples})")
        else:
            errors.append(f"maze_matrix contains non-numeric values of dtype {maze_matrix.dtype}")

        start = end = None
        for name, value in (("start_point", start_point), ("end_point", end_point)):
            if value is None:
                continue
            try:
                point = parse_point(value, name)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if name == "start_point":
                start = point
            else:
                end = point
            if shape_ok and not is_inside(maze_matrix.shape, point):
                errors.append(f"{name} {list(point)} is out of bounds for maze of shape "
                              f"{maze_matrix.shape}")
            elif shape_ok and maze_matrix[point] != PATH_VALUE:
                errors.append(f"{name} {list(point)} is a wall, not a path cell")

        if (not errors and start is not None and end is not None):
            if not self._is_reachable(maze_matrix, start, end):
                errors.append(f"end_point {list(end)} is not reachable from start_point "
                              f"{list(start)}")
        return self._build_report(errors)

    @staticmethod
    def _is_reachable(maze_matrix, start, end):
        """Breadth-first reachability check over path cells."""
        visited = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current == end:
                return True
            for neighbour in open_neighbors(maze_matrix, *current):
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)
        return False

    @staticmethod
    def _build_report(errors):
        return {
            "valid": not errors,
            "errors": list(errors),
            "error_message": "; ".join(errors),
        }
