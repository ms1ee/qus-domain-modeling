"""Maze matrix validation: format, values, points and connectivity."""

from typing import List, Optional, Tuple

import numpy as np

from utils.grid import bfs_distances, label_components, parse_point, point_in_bounds


def _is_numeric_element(value) -> bool:
    """Return True for genuine numeric scalars (ints, bools, integral floats)."""
    if isinstance(value, (bool, np.bool_)):
        return True
    if isinstance(value, (int, np.integer)):
        return True
    if isinstance(value, (float, np.floating)):
        return bool(np.isfinite(value)) and float(value).is_integer()
    return False


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def inspect_matrix(self, maze_matrix) -> Tuple[Optional[np.ndarray], List[str]]:
        """Check the matrix format.

        Returns:
            (uint8_matrix, []) when valid, otherwise (None, error_messages).
        """
        if maze_matrix is None:
            return None, ["maze matrix is None"]
        if isinstance(maze_matrix, (str, bytes, dict)):
            return None, [f"maze matrix must be a numpy array or nested list, got {type(maze_matrix).__name__}"]
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:  # ragged or otherwise unconvertible input
            return None, [f"maze matrix could not be converted to an array: {exc}"]

        if arr.size == 0:
            return None, ["maze matrix is empty"]
        if arr.ndim != 2:
            return None, [f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions"]

        kind = arr.dtype.kind
        if kind == "b":
            arr = arr.astype(np.uint8)
        elif kind in "iu":
            pass
        elif kind == "f":
            if not np.all(np.isfinite(arr)):
                return None, ["maze matrix contains NaN or infinite values"]
            if not np.all(np.mod(arr, 1) == 0):
                return None, ["maze matrix contains non-integer float values"]
            arr = arr.astype(np.int64)
        elif kind == "O":
            flat = arr.ravel().tolist()
            bad = [v for v in flat if not _is_numeric_element(v)]
            if bad:
                return None, [
                    "maze matrix contains non-numeric data "
                    f"(e.g. {bad[0]!r} of type {type(bad[0]).__name__})"
                ]
            arr = np.array(flat, dtype=np.int64).reshape(arr.shape)
        else:
            return None, [f"maze matrix contains non-numeric data (dtype {arr.dtype})"]

        invalid = np.unique(arr[(arr != 0) & (arr != 1)])
        if invalid.size:
            return None, [
                "maze matrix values must be 0 (path) or 1 (wall); found invalid values "
                f"{invalid[:5].tolist()}"
            ]
        return arr.astype(np.uint8), []

    def check_points(self, maze: np.ndarray, start_point=None, end_point=None) -> List[str]:
        """Check that optional start/end points are well-formed, in bounds and open."""
        errors: List[str] = []
        for label, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                pt = parse_point(point)
            except ValueError as exc:
                errors.append(f"{label}: {exc}")
                continue
            if not point_in_bounds(pt, maze.shape):
                errors.append(f"{label} {list(pt)} is out of bounds for maze shape {tuple(maze.shape)}")
                continue
            if maze[pt] != 0:
                errors.append(f"{label} {list(pt)} is a wall cell (value 1)")
        return errors

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate a maze matrix.

        Returns:
            dict with keys:
                valid (bool), errors (list[str]), warnings (list[str]),
                connected (bool), components (int), message (str).
        """
        result = {
            "valid": False,
            "errors": [],
            "warnings": [],
            "connected": False,
            "components": 0,
            "message": "",
        }
        arr, errors = self.inspect_matrix(maze_matrix)
        if arr is None:
            result["errors"] = errors
            result["message"] = "; ".join(errors)
            return result

        errs: List[str] = []
        open_count = int(np.count_nonzero(arr == 0))
        if open_count == 0:
            errs.append("maze has no open path cells")

        _, components = label_components(arr)
        result["components"] = int(components)
        result["connected"] = components == 1
        if components > 1:
            errs.append(f"maze is disconnected: found {components} separate open regions")

        errs.extend(self.check_points(arr, start_point, end_point))

        if not errs and start_point is not None and end_point is not None:
            sp = parse_point(start_point)
            ep = parse_point(end_point)
            if bfs_distances(arr, sp)[ep] < 0:
                errs.append("end point is not reachable from start point")

        if open_count > 0 and np.count_nonzero(arr == 1) == 0:
            result["warnings"].append("maze contains no walls")

        result["errors"] = errs
        result["valid"] = not errs
        result["message"] = "maze is valid" if not errs else "; ".join(errs)
        return result
