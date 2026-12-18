"""Maze format and connectivity validation."""

import numpy as np

from algorithms.grid_utils import count_components, normalize_point, reachable_nodes


class MazeValidator:
    """Validates maze matrices and optional start/end reachability."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix.

        Checks performed:
            * type is numpy.ndarray, non-empty, 2-dimensional
            * dtype is uint8
            * values are only 0 (path) and 1 (wall)
            * open cells form a single connected region
            * start/end (if given) are inside the maze and on paths
            * end is reachable from start

        Args:
            maze_matrix: maze to validate.
            start_point: optional [row, col].
            end_point: optional [row, col].

        Returns:
            dict with keys:
                valid (bool), errors (list[str]), error_message (str),
                shape (tuple or None), dtype (str or None),
                open_cells (int or None), components (int or None),
                connected (bool or None), reachable (bool or None).
        """
        errors = []
        result = {
            "valid": False,
            "errors": errors,
            "error_message": "",
            "shape": None,
            "dtype": None,
            "open_cells": None,
            "components": None,
            "connected": None,
            "reachable": None,
        }

        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"format error: maze matrix must be a numpy.ndarray, "
                f"got {type(maze_matrix).__name__}"
            )
            return self._finish(result)

        result["shape"] = tuple(maze_matrix.shape)
        result["dtype"] = str(maze_matrix.dtype)

        if maze_matrix.size == 0:
            errors.append("empty maze: matrix has no elements")
            return self._finish(result)
        if maze_matrix.ndim != 2:
            errors.append(
                f"shape error: maze matrix must be 2-dimensional, got shape {maze_matrix.shape}"
            )
            return self._finish(result)

        if maze_matrix.dtype != np.uint8:
            errors.append(f"data type error: expected uint8, got {maze_matrix.dtype}")

        if maze_matrix.dtype.kind not in "biuf":
            errors.append("data type error: matrix values are not numeric")
            return self._finish(result)

        invalid_values = [v.item() for v in np.unique(maze_matrix) if v not in (0, 1)]
        if invalid_values:
            errors.append(
                f"value error: matrix contains values other than 0 and 1: {invalid_values[:10]}"
            )
            return self._finish(result)

        maze = maze_matrix.astype(np.uint8)
        open_cells = int(np.count_nonzero(maze == 0))
        result["open_cells"] = open_cells
        if open_cells == 0:
            errors.append("connectivity error: maze has no open paths")
            return self._finish(result)

        components = count_components(maze)
        result["components"] = components
        result["connected"] = components == 1
        if components > 1:
            errors.append(
                f"connectivity error: maze is disconnected, open cells form "
                f"{components} separate regions"
            )

        start = end = None
        if start_point is not None:
            try:
                start = normalize_point(start_point, maze.shape, "start_point")
                if maze[start] != 0:
                    errors.append(f"point error: start_point {list(start)} lies on a wall")
                    start = None
            except (TypeError, ValueError) as exc:
                errors.append(f"point error: {exc}")
        if end_point is not None:
            try:
                end = normalize_point(end_point, maze.shape, "end_point")
                if maze[end] != 0:
                    errors.append(f"point error: end_point {list(end)} lies on a wall")
                    end = None
            except (TypeError, ValueError) as exc:
                errors.append(f"point error: {exc}")

        if start is not None and end is not None:
            reachable = end in reachable_nodes(maze, start)
            result["reachable"] = reachable
            if not reachable:
                errors.append(
                    f"reachability error: end_point {list(end)} is not reachable "
                    f"from start_point {list(start)}"
                )

        return self._finish(result)

    @staticmethod
    def _finish(result):
        result["valid"] = len(result["errors"]) == 0
        result["error_message"] = "; ".join(result["errors"])
        return result
