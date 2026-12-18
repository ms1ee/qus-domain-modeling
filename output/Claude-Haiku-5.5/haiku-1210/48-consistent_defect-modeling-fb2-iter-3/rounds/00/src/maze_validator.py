"""Maze format and solvability validation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import flood_fill, normalize_point, open_grid_of


class MazeValidator:
    """Checks maze matrices for format errors and start-to-end reachability."""

    VALIDATION_RULES = (
        "data_type",
        "shape",
        "value_range",
        "start_point",
        "end_point",
        "reachability",
    )

    def __init__(self) -> None:
        self.validation_rules: List[str] = list(self.VALIDATION_RULES)

    @staticmethod
    def _to_array(maze_matrix: Any, errors: List[str]) -> Optional[np.ndarray]:
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        if isinstance(maze_matrix, np.ndarray):
            arr = maze_matrix
        else:
            try:
                arr = np.asarray(maze_matrix)
            except (TypeError, ValueError) as exc:
                errors.append(
                    f"maze matrix cannot be converted to an array (invalid or ragged structure): {exc}"
                )
                return None
        if arr.dtype == object or arr.dtype.kind in ("U", "S"):
            errors.append(f"maze matrix contains non-numeric values (dtype {arr.dtype})")
            return None
        return arr

    @staticmethod
    def _check_point(
        arr: np.ndarray, point: Any, name: str, errors: List[str]
    ) -> Optional[Tuple[int, int]]:
        try:
            location = normalize_point(point, arr.shape, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        if arr[location] != 0:
            errors.append(f"{name} {list(location)} is a wall (value {int(arr[location])})")
            return None
        return location

    def validate(
        self, maze_matrix: Any, start_point: Any = None, end_point: Any = None
    ) -> Dict[str, Any]:
        """Validate a maze.

        Returns a dict with valid (bool), is_valid (bool, same value), and
        error_messages (list of descriptive strings; empty when valid).
        """
        errors: List[str] = []
        arr = self._to_array(maze_matrix, errors)
        if arr is None:
            return self._result(errors)

        if arr.dtype.kind not in ("i", "u", "b"):
            errors.append(
                f"incorrect data type {arr.dtype}: maze matrices must use an integer dtype such as uint8"
            )
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return self._result(errors)
        if arr.ndim != 2:
            errors.append(
                f"incorrect shape {tuple(arr.shape)}: maze matrix must be 2-dimensional"
            )
            return self._result(errors)

        values_ok = arr.dtype.kind in ("i", "u", "b")
        if values_ok:
            invalid_mask = ~np.isin(arr, (0, 1))
            invalid_count = int(np.count_nonzero(invalid_mask))
            if invalid_count:
                sample = arr[invalid_mask].ravel()[0]
                errors.append(
                    f"maze matrix contains {invalid_count} value(s) other than 0 and 1 "
                    f"(e.g. {sample})"
                )
                values_ok = False

        start = None
        end = None
        if start_point is not None:
            start = self._check_point(arr, start_point, "start_point", errors)
        if end_point is not None:
            end = self._check_point(arr, end_point, "end_point", errors)

        if start is not None and end is not None and values_ok:
            reachable = flood_fill(open_grid_of(arr), start)
            if end not in reachable:
                errors.append(
                    f"end_point {list(end)} is not reachable from start_point {list(start)}"
                )
        return self._result(errors)

    def _result(self, errors: List[str]) -> Dict[str, Any]:
        is_valid = not errors
        return {
            "valid": is_valid,
            "is_valid": is_valid,
            "error_messages": list(errors),
            "rules": list(self.validation_rules),
        }
