"""Maze format and connectivity validation."""

import numpy as np

from algorithms.common import (
    count_open_components,
    is_reachable,
    normalize_point,
)


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
            - matrix is present, convertible to an array, non-empty and 2D
            - dtype is an integer/boolean type (uint8 recommended)
            - values are only 0 (path) or 1 (wall)
            - open cells form a single connected region
            - start/end (if given) are inside the maze, on paths, and mutually reachable

        Returns:
            dict with keys: valid (bool), errors (list[str]), warnings (list[str]),
            message (str), shape, dtype, component_count, connected, reachable.
        """
        errors = []
        warnings = []
        arr = None
        details = {
            "shape": None,
            "dtype": None,
            "component_count": None,
            "connected": None,
            "reachable": None,
        }

        if maze_matrix is None:
            errors.append("maze matrix is None")
        else:
            try:
                arr = np.asarray(maze_matrix)
            except (ValueError, TypeError) as exc:
                errors.append(f"maze matrix cannot be converted to a numpy array: {exc}")

        if arr is not None:
            details["shape"] = list(arr.shape)
            details["dtype"] = str(arr.dtype)
            self._check_format(arr, errors, warnings)

        if not errors:
            rows, cols = arr.shape
            grid = (arr == 0).tolist()
            components = count_open_components(grid, rows, cols)
            details["component_count"] = components
            details["connected"] = components == 1
            if components == 0:
                errors.append("maze contains no open path cells (value 0)")
            elif components > 1:
                errors.append(f"maze is disconnected: found {components} separate path regions")

            start = self._check_point(start_point, grid, rows, cols, "start point", errors)
            end = self._check_point(end_point, grid, rows, cols, "end point", errors)
            if start is not None and end is not None and not errors:
                reachable = is_reachable(grid, rows, cols, start, end)
                details["reachable"] = reachable
                if not reachable:
                    errors.append(
                        f"end point {list(end)} is not reachable from start point {list(start)}"
                    )

        valid = not errors
        if valid:
            message = "Maze is valid."
        else:
            message = "Maze is invalid: " + "; ".join(errors)
        result = {"valid": valid, "errors": errors, "warnings": warnings, "message": message}
        result.update(details)
        return result

    @staticmethod
    def _check_format(arr, errors, warnings):
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return
        if arr.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got shape {arr.shape}")
            return
        if arr.dtype.kind not in "biu":
            errors.append(
                f"incorrect data type {arr.dtype}: expected an integer type (uint8 recommended)"
            )
            return
        if arr.dtype != np.uint8:
            warnings.append(f"dtype {arr.dtype} is not uint8; uint8 is recommended")
        invalid = ~np.isin(arr, (0, 1))
        if invalid.any():
            sample = np.unique(arr[invalid])[:5].tolist()
            errors.append(f"matrix contains values other than 0 and 1, e.g. {sample}")

    @staticmethod
    def _check_point(point, grid, rows, cols, name, errors):
        if point is None:
            return None
        try:
            coord = normalize_point(point, name)
        except ValueError as exc:
            errors.append(f"invalid {name}: {exc}")
            return None
        r, c = coord
        if not (0 <= r < rows and 0 <= c < cols):
            errors.append(f"{name} {list(coord)} is out of bounds for shape ({rows}, {cols})")
            return None
        if not grid[r][c]:
            errors.append(f"{name} {list(coord)} is a wall (value 1)")
            return None
        return coord
