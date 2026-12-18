"""Maze matrix validation: format, content, connectivity and point checks."""

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    count_components,
    distance_map,
    parse_point,
)


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with:
          valid         -- True when no problems were found
          errors        -- list of human-readable error descriptions
          error_message -- all errors joined with "; " (empty when valid)
        """
        errors = []
        maze = self._check_format(maze_matrix, errors)
        if maze is not None:
            self._check_content(maze, errors)
            start = self._check_point(maze, start_point, "start_point", errors)
            end = self._check_point(maze, end_point, "end_point", errors)
            if start is not None and end is not None and maze[end[0], end[1]] == PATH_VALUE:
                if distance_map(maze, start)[end[0], end[1]] < 0:
                    errors.append(
                        f"end point {list(end)} is not reachable from start point {list(start)}"
                    )
        return {
            "valid": not errors,
            "errors": errors,
            "error_message": "; ".join(errors),
        }

    @staticmethod
    def _check_format(maze_matrix, errors):
        """Check type, dimensionality and values. Returns a uint8 array or None."""
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            errors.append(f"maze matrix cannot be converted to an array: {exc}")
            return None
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return None
        if arr.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
            return None
        if arr.dtype.kind not in "biuf":
            errors.append(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
            return None
        invalid = (arr != 0) & (arr != 1)
        if bool(invalid.any()):
            bad = np.unique(arr[invalid])
            errors.append(
                f"maze matrix may only contain 0 (path) and 1 (wall); found {bad[:5].tolist()}"
            )
            return None
        return arr.astype(np.uint8)

    @staticmethod
    def _check_content(maze, errors):
        """Check that open cells exist and form a single connected region."""
        if not bool((maze == PATH_VALUE).any()):
            errors.append("maze has no open (path) cells")
            return
        components = count_components(maze)
        if components > 1:
            errors.append(
                f"maze is disconnected: open cells form {components} separate regions"
            )

    @staticmethod
    def _check_point(maze, point, name, errors):
        """Validate an optional point. Returns a tuple or None."""
        if point is None:
            return None
        try:
            p = parse_point(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        r, c = p
        rows, cols = maze.shape
        if not (0 <= r < rows and 0 <= c < cols):
            errors.append(f"{name} {list(p)} is out of bounds for maze of shape {rows}x{cols}")
            return None
        if maze[r, c] != PATH_VALUE:
            errors.append(f"{name} {list(p)} is a wall")
            return None
        return p
