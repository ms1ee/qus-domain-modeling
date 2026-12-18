"""Maze format, connectivity and reachability validation."""
import numpy as np

from algorithms.common import bfs_distances, count_open_components, normalize_point


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def check_format(self, maze_matrix):
        """Check type, dimensionality, data type and value range only.

        Returns a list of error strings (empty when the format is valid).
        """
        if maze_matrix is None:
            return ["maze matrix is None"]
        if not isinstance(maze_matrix, np.ndarray):
            return [f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
        if maze_matrix.ndim != 2:
            return [f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions "
                    f"with shape {maze_matrix.shape}"]
        if maze_matrix.size == 0:
            return ["maze matrix is empty"]
        if not (np.issubdtype(maze_matrix.dtype, np.integer) or maze_matrix.dtype == bool):
            return [f"incorrect data type {maze_matrix.dtype}: expected an integer array "
                    "with values 0 and 1 (uint8 recommended)"]
        invalid = np.unique(maze_matrix[~np.isin(maze_matrix, (0, 1))])
        if invalid.size:
            return [f"maze matrix contains values other than 0 and 1: {invalid[:5].tolist()}"]
        return []

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optionally its start and end points.

        Returns:
            dict with valid (bool), errors (list[str]), warnings (list[str]),
            error_message (str or None), connected, reachable, components,
            open_cells and shape.
        """
        errors = []
        warnings = []
        info = {"connected": False, "reachable": None, "components": 0,
                "open_cells": 0, "shape": None}
        try:
            errors.extend(self.check_format(maze_matrix))
            if not errors:
                info["shape"] = (int(maze_matrix.shape[0]), int(maze_matrix.shape[1]))
                if maze_matrix.dtype != np.uint8:
                    warnings.append(f"data type {maze_matrix.dtype} is not uint8; "
                                    "values are valid but uint8 is the standard format")
                open_cells = int(np.count_nonzero(maze_matrix == 0))
                info["open_cells"] = open_cells
                if open_cells == 0:
                    errors.append("maze has no open path cells (value 0)")
                components = count_open_components(maze_matrix)
                info["components"] = components
                if components > 1:
                    errors.append(f"maze is disconnected: open cells form {components} "
                                  "separate regions")
                info["connected"] = open_cells > 0 and components == 1

                start = self._check_point(maze_matrix, start_point, "start_point", errors)
                end = self._check_point(maze_matrix, end_point, "end_point", errors)
                if start is not None and end is not None:
                    dist = bfs_distances(maze_matrix, start)
                    info["reachable"] = end in dist
                    if not info["reachable"]:
                        errors.append(f"end point {list(end)} is not reachable from start point "
                                      f"{list(start)}")
        except Exception as exc:  # defensive: validation must never crash
            errors.append(f"unexpected validation error: {exc}")

        valid = not errors
        return {
            "valid": valid,
            "errors": errors,
            "warnings": warnings,
            "error_message": None if valid else "; ".join(errors),
            **info,
        }

    @staticmethod
    def _check_point(maze, point, name, errors):
        if point is None:
            return None
        try:
            coord = normalize_point(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        rows, cols = maze.shape
        if not (0 <= coord[0] < rows and 0 <= coord[1] < cols):
            errors.append(f"{name} {list(coord)} is out of bounds for maze shape {(rows, cols)}")
            return None
        if int(maze[coord[0], coord[1]]) != 0:
            errors.append(f"{name} {list(coord)} is a wall, not a path cell")
            return None
        return coord
