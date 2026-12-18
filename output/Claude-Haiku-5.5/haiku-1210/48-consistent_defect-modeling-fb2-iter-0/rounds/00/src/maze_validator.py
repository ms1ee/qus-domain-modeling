"""Maze format and reachability validation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.grid_utils import (
    PATH_VALUE,
    check_point_in_bounds,
    find_non_binary_values,
    parse_point,
    reachable_mask,
)


class MazeValidator:
    """Validates maze matrices.

    Full mode (default) checks values, data type, shape, and start/end
    reachability. With check_value_range_only=True, only the value range
    (and numeric content) is checked.
    """

    def __init__(self, check_value_range_only: bool = False) -> None:
        self.check_value_range_only = bool(check_value_range_only)

    def validate(self, maze_matrix: Any, start_point: Any = None,
                 end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze.

        Returns:
            Dict with valid (bool), is_valid (bool, same value), error_messages
            (list of str) and error (joined message or None).
        """
        errors: List[str] = []
        arr = self._load_array(maze_matrix, errors)
        if arr is None:
            return self._result(errors)

        numeric = np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_
        if not numeric:
            errors.append(f"incorrect data type {arr.dtype}: maze values must be numeric")
            return self._result(errors)

        binary = self._check_values(arr, errors)
        structure_ok = True
        if not self.check_value_range_only:
            self._check_dtype(arr, errors)
            structure_ok = self._check_shape(arr, errors)

        if not self.check_value_range_only and binary and structure_ok:
            start = self._check_point(start_point, "start_point", arr, errors)
            end = self._check_point(end_point, "end_point", arr, errors)
            if start is not None and end is not None:
                reach = reachable_mask(arr, start)
                if not reach[end[0], end[1]]:
                    errors.append(
                        f"end point {end} is not reachable from start point {start}"
                    )
        return self._result(errors)

    @staticmethod
    def _load_array(maze_matrix: Any, errors: List[str]) -> Optional[np.ndarray]:
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        if isinstance(maze_matrix, (str, bytes)):
            errors.append("incorrect data type: maze matrix must be an array, got a string")
            return None
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            errors.append(f"maze matrix cannot be converted to a numeric array: {exc}")
            return None
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return None
        return arr

    @staticmethod
    def _check_values(arr: np.ndarray, errors: List[str]) -> bool:
        invalid = find_non_binary_values(arr)
        if invalid:
            errors.append(f"maze matrix contains values other than 0 and 1: {invalid[:5]}")
            return False
        return True

    def _check_dtype(self, arr: np.ndarray, errors: List[str]) -> None:
        if not (np.issubdtype(arr.dtype, np.integer) or arr.dtype == np.bool_):
            errors.append(f"incorrect data type {arr.dtype}: expected an integer matrix such as uint8")

    @staticmethod
    def _check_shape(arr: np.ndarray, errors: List[str]) -> bool:
        if arr.ndim != 2:
            errors.append(f"incorrect shape {arr.shape}: maze matrix must be 2-D")
            return False
        return True

    @staticmethod
    def _check_point(point: Any, name: str, arr: np.ndarray, errors: List[str]) -> Optional[Tuple[int, int]]:
        if point is None:
            return None
        try:
            parsed = parse_point(point, name)
            check_point_in_bounds(parsed, arr.shape, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        if arr[parsed[0], parsed[1]] != PATH_VALUE:
            errors.append(f"{name} {parsed} is a wall (value 1)")
            return None
        return parsed[0], parsed[1]

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        valid = len(errors) == 0
        return {
            "valid": valid,
            "is_valid": valid,
            "error_messages": list(errors),
            "error": "; ".join(errors) if errors else None,
        }
