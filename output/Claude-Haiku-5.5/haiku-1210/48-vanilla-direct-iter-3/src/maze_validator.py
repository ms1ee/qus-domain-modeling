"""Maze format and connectivity validation."""

import numpy as np

from algorithms.common import bfs_distances, count_components, parse_point


class MazeValidator:
    """Validates maze matrices, start/end points and connectivity."""

    def check_format(self, maze_matrix):
        """Check data type, shape and value range.

        Returns:
            (array_or_None, errors, warnings)
        """
        errors = []
        warnings = []
        if maze_matrix is None:
            return None, ["maze matrix is None"], warnings
        if isinstance(maze_matrix, (str, bytes, dict)):
            return None, [
                f"incorrect data type {type(maze_matrix).__name__}: "
                "maze matrix must be a numpy array of integers"
            ], warnings
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:  # noqa: BLE001
            return None, [f"maze matrix cannot be converted to an array: {exc}"], warnings
        if arr.size == 0:
            return None, ["maze matrix is empty"], warnings
        if arr.dtype.kind not in ("b", "i", "u"):
            return None, [
                f"incorrect data type {arr.dtype}: maze matrix must be integer (uint8) "
                "with values 0 and 1"
            ], warnings
        if arr.dtype != np.uint8:
            warnings.append(f"dtype is {arr.dtype}; uint8 is the recommended maze dtype")
        if arr.ndim != 2:
            return None, [
                f"incorrect shape {tuple(arr.shape)}: maze matrix must be 2-dimensional"
            ], warnings
        bad = (arr != 0) & (arr != 1)
        if bool(bad.any()):
            count = int(np.count_nonzero(bad))
            sample = np.unique(arr[bad])[:5].tolist()
            errors.append(
                f"maze matrix contains {count} value(s) other than 0 and 1, e.g. {sample}"
            )
        return arr, errors, warnings

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Fully validate a maze.

        Returns:
            dict with keys valid (bool), errors (list[str]), warnings (list[str]),
            error_message (str), shape, open_cells, is_connected, region_count,
            reachable (bool or None).
        """
        result = {
            "valid": False,
            "errors": [],
            "warnings": [],
            "error_message": "",
            "shape": None,
            "open_cells": 0,
            "is_connected": False,
            "region_count": 0,
            "reachable": None,
        }
        arr, errors, warnings = self.check_format(maze_matrix)
        result["errors"].extend(errors)
        result["warnings"].extend(warnings)
        if arr is None or errors:
            return self._finalize(result)

        result["shape"] = tuple(int(x) for x in arr.shape)
        open_mask = arr == 0
        open_cells = int(np.count_nonzero(open_mask))
        result["open_cells"] = open_cells
        if open_cells == 0:
            result["errors"].append("maze has no open cells (no path values 0)")
            return self._finalize(result)

        start = None
        end = None
        if start_point is not None:
            start = self._check_point(start_point, arr, "start_point", result["errors"])
        if end_point is not None:
            end = self._check_point(end_point, arr, "end_point", result["errors"])

        grid = open_mask.tolist()
        regions = count_components(grid)
        result["region_count"] = regions
        result["is_connected"] = regions == 1
        if regions > 1:
            result["errors"].append(
                f"maze is not connected: found {regions} separate open regions"
            )

        if start is not None and end is not None:
            reachable = end in bfs_distances(grid, start)
            result["reachable"] = reachable
            if not reachable:
                result["errors"].append(
                    f"end_point [{end[0]}, {end[1]}] is not reachable from "
                    f"start_point [{start[0]}, {start[1]}]"
                )
        return self._finalize(result)

    @staticmethod
    def _check_point(point, arr, name, errors):
        try:
            r, c = parse_point(point, arr.shape, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        if int(arr[r, c]) != 0:
            errors.append(f"{name} [{r}, {c}] is a wall (value 1)")
            return None
        return r, c

    @staticmethod
    def _finalize(result):
        result["valid"] = len(result["errors"]) == 0
        result["error_message"] = "; ".join(result["errors"])
        return result
