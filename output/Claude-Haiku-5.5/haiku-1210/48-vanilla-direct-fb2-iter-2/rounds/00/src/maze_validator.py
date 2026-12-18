"""Maze format, connectivity and reachability validation."""

from algorithms.common import bfs_distances, check_maze_format, check_point, count_components


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
          - numpy.ndarray, non-empty, 2-D shape, integer data type
          - values only 0 (path) and 1 (wall)
          - at least one open cell and a single connected open region
          - start/end (if given) are in bounds, open, and end is reachable from start

        Returns:
            dict with valid (bool), errors (list[str]), message (str),
            is_connected (bool or None), reachable (bool or None),
            open_cells (int), components (int).
        """
        result = {
            "valid": False,
            "errors": [],
            "message": "",
            "is_connected": None,
            "reachable": None,
            "open_cells": 0,
            "components": 0,
        }
        errors = check_maze_format(maze_matrix)
        if errors:
            return self._finish(result, errors)

        maze = maze_matrix
        result["open_cells"] = int((maze == 0).sum())
        if result["open_cells"] == 0:
            errors.append("maze contains no open (0) cells")

        components = count_components(maze)
        result["components"] = components
        if components > 1:
            result["is_connected"] = False
            errors.append(
                f"maze is not connected: found {components} disconnected open regions"
            )
        elif components == 1:
            result["is_connected"] = True

        start = end = None
        for label, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                checked = check_point(maze, point, label)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if label == "start_point":
                start = checked
            else:
                end = checked

        if start is not None and end is not None:
            reachable = end in bfs_distances(maze, start)
            result["reachable"] = reachable
            if not reachable:
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)}"
                )

        return self._finish(result, errors)

    @staticmethod
    def _finish(result, errors):
        result["errors"] = list(errors)
        result["valid"] = not errors
        if result["valid"]:
            result["message"] = "Maze is valid."
        else:
            result["message"] = "Maze validation failed: " + "; ".join(errors)
        return result
