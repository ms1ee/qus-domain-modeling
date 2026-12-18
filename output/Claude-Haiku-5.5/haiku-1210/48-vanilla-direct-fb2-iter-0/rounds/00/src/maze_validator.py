"""Maze format and connectivity validation."""

import numpy as np

from algorithms.common import (
    bfs_distances,
    count_components,
    check_point_on_maze,
    to_open_grid,
)


class MazeValidator:
    """Validate maze matrices, endpoints and reachability."""

    def check_format(self, maze_matrix):
        """Return a list of format error messages (empty when the format is valid)."""
        if maze_matrix is None:
            return ["maze matrix is None"]
        if not isinstance(maze_matrix, np.ndarray):
            return [f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
        dtype = maze_matrix.dtype
        if not (np.issubdtype(dtype, np.number) or dtype == np.bool_):
            return [f"maze matrix contains non-numeric data (dtype {dtype})"]

        errors = []
        if dtype != np.uint8:
            errors.append(f"incorrect data type {dtype}, expected uint8")
        if maze_matrix.ndim != 2:
            errors.append(f"incorrect shape {maze_matrix.shape}, expected a 2-dimensional matrix")
        elif maze_matrix.size == 0:
            errors.append("maze matrix is empty")
        if maze_matrix.size and not np.isin(maze_matrix, (0, 1)).all():
            bad = np.unique(maze_matrix[~np.isin(maze_matrix, (0, 1))])
            errors.append(f"maze contains values other than 0 and 1: {bad[:5].tolist()}")
        return errors

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze, optionally checking endpoints and reachability.

        Returns a dict with:
            valid (bool), errors (list[str]), warnings (list[str]),
            connected (bool), reachable (bool or None), shape, open_cells,
            components (number of separate open regions).
        """
        errors = self.check_format(maze_matrix)
        result = {
            "valid": False,
            "errors": errors,
            "warnings": [],
            "connected": False,
            "reachable": None,
            "shape": None,
            "open_cells": 0,
            "components": 0,
        }
        if errors:
            return result

        maze = maze_matrix
        result["shape"] = [int(maze.shape[0]), int(maze.shape[1])]
        open_count = int(np.count_nonzero(maze == 0))
        result["open_cells"] = open_count
        if open_count == 0:
            errors.append("maze contains no open path cells (no 0 values)")
            return result

        open_grid = to_open_grid(maze)
        components = count_components(open_grid)
        result["components"] = components
        result["connected"] = components == 1
        if components > 1:
            errors.append(f"maze is not connected: open cells form {components} disconnected regions")

        start = None
        end = None
        if start_point is not None:
            try:
                start = check_point_on_maze(maze, start_point, "start point")
            except ValueError as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = check_point_on_maze(maze, end_point, "end point")
            except ValueError as exc:
                errors.append(str(exc))

        if start is not None and end is not None:
            reachable = end in bfs_distances(open_grid, start)
            result["reachable"] = reachable
            if not reachable:
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)}"
                )
        elif (start_point is None) != (end_point is None):
            result["warnings"].append("only one endpoint provided; reachability check skipped")

        result["valid"] = not errors
        return result
