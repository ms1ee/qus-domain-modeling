"""Maze format, connectivity and reachability validation."""

import numpy as np

from algorithms.base import bfs_distances, count_open_components, normalize_point


class MazeValidator:
    """Validate maze matrices and optional start / end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
          * the matrix is a non-empty 2-D numpy array
          * the data type is integer (uint8 expected)
          * every value is 0 (path) or 1 (wall)
          * the open cells form one connected region
          * optional start / end points are in bounds, open and mutually reachable

        Returns:
            dict with valid (bool), errors (list of messages),
            error_message (joined string, empty when valid),
            components (number of open regions or None) and
            reachable (bool or None when no start/end was given).
        """
        errors = []
        info = {"components": None, "reachable": None}

        if maze_matrix is None:
            errors.append("maze_matrix must not be None")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"incorrect data type: maze_matrix must be a numpy.ndarray, "
                f"got {type(maze_matrix).__name__}"
            )
        elif maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
        elif maze_matrix.ndim != 2:
            errors.append(
                f"incorrect shape: maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}"
            )
        elif maze_matrix.dtype.kind not in "biu":
            errors.append(
                f"incorrect data type {maze_matrix.dtype}: maze_matrix must hold integer values (uint8 expected)"
            )
        else:
            values = np.unique(maze_matrix)
            invalid = values[~np.isin(values, [0, 1])]
            if invalid.size > 0:
                errors.append(
                    f"invalid values {invalid.tolist()}: maze_matrix may only contain 0 (path) and 1 (wall)"
                )
            else:
                self._check_structure(maze_matrix, start_point, end_point, errors, info)

        return {
            "valid": not errors,
            "errors": errors,
            "error_message": "; ".join(errors),
            "components": info["components"],
            "reachable": info["reachable"],
        }

    @staticmethod
    def _check_structure(maze, start_point, end_point, errors, info):
        """Run connectivity and point checks on a well-formed 0/1 matrix."""
        open_mask = maze == 0
        if not open_mask.any():
            errors.append("maze contains no passable cells (no 0 values)")
            info["components"] = 0
            return

        components = count_open_components(open_mask)
        info["components"] = components
        if components > 1:
            errors.append(
                f"maze is disconnected: found {components} separate open regions"
            )

        start = None
        end = None
        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                coords = normalize_point(point, name)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if not (0 <= coords[0] < maze.shape[0] and 0 <= coords[1] < maze.shape[1]):
                errors.append(
                    f"{name} {coords} is out of bounds for maze of shape {maze.shape}"
                )
                continue
            if maze[coords[0], coords[1]] != 0:
                errors.append(f"{name} {coords} is a wall (value 1)")
                continue
            if name == "start_point":
                start = coords
            else:
                end = coords

        if start is not None and end is not None:
            distances, _ = bfs_distances(open_mask, start)
            reachable = (end[0], end[1]) in distances
            info["reachable"] = reachable
            if not reachable:
                errors.append(
                    f"end_point {end} is not reachable from start_point {start}"
                )
