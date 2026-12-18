"""Structural and connectivity validation for maze matrices."""

import os
import sys
from typing import Any, Dict, List, Optional

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import numpy as np  # noqa: E402

from config import WALL  # noqa: E402
from algorithms.common import bfs_distances, count_open_regions, normalize_point  # noqa: E402


class MazeValidator:
    """Checks maze matrices for format errors and connectivity problems."""

    name = "MazeValidator"

    def validate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Validate a maze and optional start/end points.

        Returns:
            Dict with valid (bool), errors (list of str), error_messages (same
            list), message (summary string) and info (statistics).
        """
        errors: List[str] = []
        info: Dict[str, Any] = {"rows": None, "cols": None, "open_regions": None}

        arr = self._check_matrix(maze_matrix, errors)
        if arr is None:
            return self._result(errors, info)

        rows, cols = arr.shape
        info["rows"], info["cols"] = rows, cols

        start = self._check_point(start_point, arr, "start_point", errors)
        end = self._check_point(end_point, arr, "end_point", errors)

        regions = count_open_regions(arr)
        info["open_regions"] = regions
        if regions == 0:
            errors.append("maze contains no open path cells")
        elif regions > 1:
            errors.append(f"maze is disconnected: found {regions} separate open regions")

        if start is not None and end is not None:
            reachable = bfs_distances(arr, start)
            if end not in reachable:
                errors.append("end point is not reachable from start point")

        return self._result(errors, info)

    @staticmethod
    def _check_matrix(maze_matrix, errors: List[str]) -> Optional[np.ndarray]:
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:
            errors.append(f"maze matrix cannot be converted to an array: {exc}")
            return None
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return None
        if arr.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
            return None
        if arr.dtype.kind not in "biuf":
            errors.append(f"maze matrix contains non-numeric data (dtype {arr.dtype})")
            return None
        invalid = int(np.count_nonzero(~((arr == 0) | (arr == 1))))
        if invalid:
            errors.append(
                f"maze matrix contains {invalid} value(s) other than 0 (path) and 1 (wall)"
            )
            return None
        return arr.astype(np.uint8)

    @staticmethod
    def _check_point(point, arr: np.ndarray, name: str, errors: List[str]):
        if point is None:
            return None
        rows, cols = arr.shape
        try:
            coord = normalize_point(point, rows, cols, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        if arr[coord] == WALL:
            errors.append(f"{name} {list(coord)} is a wall")
            return None
        return coord

    @staticmethod
    def _result(errors: List[str], info: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "valid": len(errors) == 0,
            "errors": list(errors),
            "error_messages": list(errors),
            "message": "maze is valid" if not errors else "; ".join(errors),
            "info": info,
        }
