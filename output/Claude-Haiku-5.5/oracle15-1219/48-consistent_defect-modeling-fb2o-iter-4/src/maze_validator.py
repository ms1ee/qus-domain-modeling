"""Maze format and solvability validation."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import parse_point, reachable


class MazeValidator:
    """Validate maze matrices and optional start/end reachability.

    With ``check_values_only=True`` only the 0/1 value range is checked.
    Otherwise dtype, shape, start/end validity and reachability are checked too.
    """

    def __init__(self, check_values_only: bool = False) -> None:
        self.check_values_only = bool(check_values_only)

    def validate(
        self,
        maze_matrix: Any,
        start_point: Optional[Any] = None,
        end_point: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Return ``{"valid": bool, "errors": [...], "error_messages": [...]}``."""
        errors: List[str] = []
        arr: Optional[np.ndarray] = None

        if maze_matrix is None:
            errors.append("Maze matrix is None.")
        elif isinstance(maze_matrix, (str, bytes)):
            errors.append("Maze matrix must be a numeric array, not a string.")
        else:
            try:
                arr = np.asarray(maze_matrix)
            except Exception as exc:
                errors.append(f"Maze matrix cannot be converted to an array: {exc}")

        if arr is not None:
            if arr.size == 0:
                errors.append("Maze matrix is empty.")
            else:
                kind = arr.dtype.kind
                if kind not in "biuf":
                    errors.append(
                        f"Incorrect data type {arr.dtype}: maze matrix must be numeric."
                    )
                elif not self.check_values_only and kind not in "biu":
                    errors.append(
                        f"Incorrect data type {arr.dtype}: maze matrix must be integer-valued."
                    )
                if kind in "biuf":
                    invalid = ~np.isin(arr, [0, 1])
                    invalid_count = int(np.count_nonzero(invalid))
                    if invalid_count:
                        sample = np.unique(arr[invalid])[:5].tolist()
                        errors.append(
                            f"Maze matrix contains {invalid_count} value(s) other than 0 and 1 "
                            f"(examples: {sample})."
                        )
                if not self.check_values_only and arr.ndim != 2:
                    errors.append(
                        f"Incorrect shape {arr.shape}: maze matrix must be 2-dimensional."
                    )

        if (
            arr is not None
            and not errors
            and not self.check_values_only
            and (start_point is not None or end_point is not None)
        ):
            self._check_endpoints(arr, start_point, end_point, errors)

        return {
            "valid": not errors,
            "is_valid": not errors,
            "errors": errors,
            "error_messages": errors,
        }

    @staticmethod
    def _check_endpoints(arr, start_point, end_point, errors: List[str]) -> None:
        open_mask = arr == 0
        start = end = None
        if start_point is not None:
            try:
                start = parse_point(start_point, "Start point", arr.shape)
                if not open_mask[start]:
                    errors.append(f"Start point {list(start)} is a wall.")
                    start = None
            except ValueError as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = parse_point(end_point, "End point", arr.shape)
                if not open_mask[end]:
                    errors.append(f"End point {list(end)} is a wall.")
                    end = None
            except ValueError as exc:
                errors.append(str(exc))
        if start is not None and end is not None and not reachable(open_mask, start, end):
            errors.append(
                f"End point {list(end)} is not reachable from start point {list(start)}."
            )
