"""Maze format and connectivity validation."""

import numpy as np

from algorithms._common import count_components, is_reachable, parse_point


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    @staticmethod
    def _coerce(maze_matrix, errors):
        if maze_matrix is None:
            errors.append("maze_matrix is None")
            return None
        if isinstance(maze_matrix, np.ndarray):
            return maze_matrix
        try:
            return np.asarray(maze_matrix)
        except Exception as exc:
            errors.append(f"maze_matrix cannot be converted to a numpy array: {exc}")
            return None

    @staticmethod
    def _check_format(arr, errors, warnings, checks):
        """Check emptiness, shape, data type and value range. Returns True when all pass."""
        if arr.size == 0:
            errors.append("maze_matrix is empty")
            return False
        if arr.ndim != 2:
            errors.append(f"incorrect shape {tuple(arr.shape)}: maze must be 2-dimensional")
            return False
        checks["shape"] = True
        if not (np.issubdtype(arr.dtype, np.integer) or arr.dtype == np.bool_):
            errors.append(f"incorrect data type {arr.dtype}: expected an integer matrix (uint8)")
            return False
        if arr.dtype != np.uint8:
            warnings.append(f"data type is {arr.dtype}; uint8 is the recommended format")
        checks["dtype"] = True
        invalid = ~((arr == 0) | (arr == 1))
        if np.any(invalid):
            bad_value = arr[invalid].flat[0]
            errors.append(
                f"matrix contains {int(np.count_nonzero(invalid))} value(s) other than 0 and 1 "
                f"(for example {bad_value})"
            )
            return False
        checks["values"] = True
        return True

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks data type, value range (0/1), shape, optional start/end points,
        connectivity of open cells and reachability from start to end.

        Returns:
            dict with valid (bool), errors (list[str]), warnings (list[str]),
            error_message (str or None), message (str), checks (dict),
            components (int or None) and shape (list or None).
        """
        errors = []
        warnings = []
        checks = {
            "shape": False,
            "dtype": False,
            "values": False,
            "start_point": None,
            "end_point": None,
            "connectivity": None,
            "reachability": None,
        }
        components = None
        shape = None

        arr = self._coerce(maze_matrix, errors)
        if arr is not None and self._check_format(arr, errors, warnings, checks):
            shape = list(arr.shape)
            passable = arr == 0
            points = {}
            for name, value in (("start_point", start_point), ("end_point", end_point)):
                if value is None:
                    continue
                try:
                    point = parse_point(value, arr.shape, name)
                except ValueError as exc:
                    errors.append(str(exc))
                    checks[name] = False
                    continue
                if not passable[point]:
                    errors.append(f"{name} {list(point)} lies on a wall")
                    checks[name] = False
                else:
                    checks[name] = True
                    points[name] = point

            components = count_components(passable)
            if components == 0:
                errors.append("maze has no open paths")
                checks["connectivity"] = False
            elif components > 1:
                errors.append(f"maze is disconnected: found {components} separate open regions")
                checks["connectivity"] = False
            else:
                checks["connectivity"] = True

            if "start_point" in points and "end_point" in points and components >= 1:
                reachable = is_reachable(passable, points["start_point"], points["end_point"])
                checks["reachability"] = reachable
                if not reachable:
                    errors.append("end_point is not reachable from start_point")

        valid = not errors
        return {
            "valid": valid,
            "errors": errors,
            "warnings": warnings,
            "error_message": None if valid else "; ".join(errors),
            "message": "maze is valid" if valid else "maze is invalid: " + "; ".join(errors),
            "checks": checks,
            "components": components,
            "shape": shape,
        }
