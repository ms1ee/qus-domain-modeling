"""Maze format, connectivity and reachability validation."""

import numpy as np

from algorithms.common import bfs_reachable, count_path_regions, parse_point


class MazeValidator:
    """Validates maze matrices and optional start/end reachability."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks: ndarray type, non-empty, 2D shape, numeric dtype, uint8 dtype,
        values only 0/1, at least one path cell, single connected region,
        and (when both points are given) that the end is reachable from start.

        Returns:
            dict with valid (bool), errors (list[str]), error_messages (same list),
            is_connected (bool), is_reachable (bool or None), path_regions (int).
        """
        errors = []
        result = {
            "valid": False,
            "errors": errors,
            "error_messages": errors,
            "is_connected": False,
            "is_reachable": None,
            "path_regions": 0,
        }

        if maze_matrix is None:
            errors.append("maze_matrix must not be None")
            return result
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return result
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
            return result
        if maze_matrix.ndim != 2:
            errors.append(f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}")
            return result
        if maze_matrix.dtype.kind not in "biuf":
            errors.append(f"maze_matrix must be numeric, got dtype {maze_matrix.dtype}")
            return result
        if maze_matrix.dtype != np.uint8:
            errors.append(f"maze_matrix dtype must be uint8, got {maze_matrix.dtype}")
        invalid = ~np.isin(maze_matrix, (0, 1))
        if invalid.any():
            sample = np.unique(maze_matrix[invalid])[:5].tolist()
            errors.append(
                f"maze_matrix contains {int(invalid.sum())} value(s) other than 0 (path) "
                f"and 1 (wall), e.g. {sample}"
            )
        if errors:
            return result

        maze = maze_matrix
        if not (maze == 0).any():
            errors.append("maze contains no path cells (value 0)")
            return result

        regions = count_path_regions(maze)
        result["path_regions"] = regions
        result["is_connected"] = regions == 1
        if regions > 1:
            errors.append(f"maze is not connected: path cells form {regions} separate regions")

        points = {}
        for name, value in (("start_point", start_point), ("end_point", end_point)):
            if value is None:
                continue
            try:
                coord = parse_point(value, name, maze.shape)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if maze[coord] != 0:
                errors.append(f"{name} {list(coord)} is a wall")
            else:
                points[name] = coord

        if start_point is not None and end_point is not None and len(points) == 2:
            reachable = bfs_reachable(maze, points["start_point"], points["end_point"])
            result["is_reachable"] = reachable
            if not reachable:
                errors.append("end_point is not reachable from start_point")

        result["valid"] = not errors
        return result
