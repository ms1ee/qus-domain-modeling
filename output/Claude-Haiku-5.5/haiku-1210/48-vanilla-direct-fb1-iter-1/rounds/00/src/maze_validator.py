"""Maze validation: format, values, shape, and reachability/connectivity checks."""

import numpy as np

from common import bfs_distances, check_maze_format, in_bounds, normalize_point, point_to_list


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with:
                valid (bool), errors (list[str]), warnings (list[str]),
                message (str), info (dict with shape, dtype, open_cells, reachable).
        """
        errors = []
        warnings = []
        info = {"shape": None, "dtype": None, "open_cells": 0, "reachable": None}

        format_errors = check_maze_format(maze_matrix)
        if format_errors:
            return self._result(format_errors, warnings, info)

        maze = maze_matrix
        info["shape"] = [int(maze.shape[0]), int(maze.shape[1])]
        info["dtype"] = str(maze.dtype)
        if maze.dtype != np.uint8:
            warnings.append(f"dtype {maze.dtype} is not uint8; uint8 is the standard maze dtype")

        start = self._check_point(maze, start_point, "start_point", errors)
        end = self._check_point(maze, end_point, "end_point", errors)

        open_mask = maze == 0
        open_count = int(np.count_nonzero(open_mask))
        info["open_cells"] = open_count
        if open_count == 0:
            errors.append("maze contains no open cells (value 0)")
        else:
            first = tuple(int(v) for v in np.argwhere(open_mask)[0])
            reachable_from_first = bfs_distances(maze, first)
            if len(reachable_from_first) != open_count:
                errors.append(
                    "maze is disconnected: only "
                    f"{len(reachable_from_first)} of {open_count} open cells are reachable "
                    f"from {point_to_list(first)}"
                )

            if start is not None and end is not None:
                distances = bfs_distances(maze, start)
                reachable = end in distances
                info["reachable"] = reachable
                if not reachable:
                    errors.append(
                        f"end point {point_to_list(end)} is not reachable from start point "
                        f"{point_to_list(start)}"
                    )

        return self._result(errors, warnings, info)

    @staticmethod
    def _check_point(maze, point, name, errors):
        """Normalize and check a point; append errors. Returns tuple or None."""
        if point is None:
            return None
        try:
            coord = normalize_point(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        if not in_bounds(maze.shape, coord):
            errors.append(f"{name} {point_to_list(coord)} is out of bounds for maze shape {maze.shape}")
            return None
        if maze[coord] != 0:
            errors.append(f"{name} {point_to_list(coord)} is a wall (value 1)")
            return None
        return coord

    @staticmethod
    def _result(errors, warnings, info):
        return {
            "valid": not errors,
            "errors": list(errors),
            "warnings": list(warnings),
            "message": "valid" if not errors else "; ".join(errors),
            "info": info,
        }
