"""Maze matrix and endpoint validation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import (
    Coord,
    in_bounds,
    parse_point,
    reachable_distances,
)
from config import OPEN_VALUE, WALL_VALUE


class MazeValidator:
    """Validate maze matrices and optional start/end coordinates."""

    def check_matrix(self, maze_matrix: Any) -> Tuple[Optional[np.ndarray], List[str]]:
        """Check that a matrix is a non-empty, 2D, integer/boolean matrix of 0/1 values.

        Floating-point, string, object and other non-integer dtypes are
        rejected as incorrect data types.

        Returns:
            ``(matrix, errors)`` where ``matrix`` is a uint8 ndarray when the
            check passes (otherwise None) and ``errors`` lists descriptions.
        """
        if maze_matrix is None:
            return None, ["maze matrix must not be None"]
        if isinstance(maze_matrix, (str, bytes, dict, set)):
            return None, [
                f"maze matrix must be a numpy array or nested list, "
                f"got {type(maze_matrix).__name__}"
            ]
        try:
            array = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            return None, [f"maze matrix could not be converted to an array: {exc}"]
        if array.size == 0:
            return None, ["maze matrix is empty"]
        if array.dtype.kind not in ("b", "i", "u"):
            return None, [
                f"maze matrix must contain integer or boolean values with values 0 and 1, "
                f"got dtype {array.dtype}"
            ]
        if array.ndim != 2:
            return None, [f"maze matrix must be two-dimensional, got {array.ndim} dimension(s)"]
        invalid_mask = ~np.isin(array, [0, 1])
        if np.any(invalid_mask):
            invalid = np.unique(array[invalid_mask]).tolist()[:5]
            return None, [
                f"maze values must be 0 (open) or 1 (wall); found invalid values {invalid}"
            ]
        return array.astype(np.uint8), []

    def resolve_points(self, matrix: np.ndarray, start_point: Any = None,
                       end_point: Any = None) -> Tuple[Optional[Coord], Optional[Coord], List[str]]:
        """Parse optional endpoints and check bounds and wall status.

        Returns:
            ``(start, end, errors)``; an endpoint is None when it was not
            supplied or failed validation.
        """
        errors: List[str] = []
        resolved: List[Optional[Coord]] = []
        for name, raw in (("start_point", start_point), ("end_point", end_point)):
            if raw is None:
                resolved.append(None)
                continue
            try:
                coord = parse_point(raw, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                resolved.append(None)
                continue
            if not in_bounds(matrix.shape, coord):
                errors.append(
                    f"{name} {list(coord)} is out of bounds for maze of shape "
                    f"{matrix.shape[0]}x{matrix.shape[1]}"
                )
                resolved.append(None)
                continue
            if matrix[coord[0], coord[1]] == WALL_VALUE:
                errors.append(f"{name} {list(coord)} is a wall, not an open cell")
                resolved.append(None)
                continue
            resolved.append(coord)
        return resolved[0], resolved[1], errors

    def has_open_cells(self, matrix: np.ndarray) -> bool:
        """Return True if the matrix contains at least one open cell."""
        return bool(np.any(matrix == OPEN_VALUE))

    def is_connected(self, matrix: np.ndarray) -> bool:
        """Return True if all open cells form a single 4-connected region."""
        open_cells = np.argwhere(matrix == OPEN_VALUE)
        if open_cells.size == 0:
            return False
        first = (int(open_cells[0][0]), int(open_cells[0][1]))
        return len(reachable_distances(matrix, first)) == len(open_cells)

    def validate(self, maze_matrix: Any, start_point: Any = None,
                 end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze and optional endpoints.

        Checks performed:
          * matrix format (non-empty, integer/boolean, 2D, values only 0 and 1);
          * endpoint format, bounds and that endpoints are open cells;
          * if both endpoints are given, that the end is reachable from the start;
          * if no endpoints are given, that all open cells are connected.

        Returns:
            Dictionary with ``valid`` (bool), ``errors`` (list of str),
            ``warnings`` (list of str) and ``error_message`` (joined errors).
        """
        matrix, matrix_errors = self.check_matrix(maze_matrix)
        if matrix_errors:
            return self._report(matrix_errors, [])

        warnings: List[str] = []
        start, end, errors = self.resolve_points(matrix, start_point, end_point)
        if errors:
            return self._report(errors, warnings)

        if not self.has_open_cells(matrix):
            errors.append("maze contains no open cells")
        elif start is not None and end is not None:
            if end not in reachable_distances(matrix, start):
                errors.append(
                    f"end_point {list(end)} is not reachable from start_point "
                    f"{list(start)}: maze is disconnected between them"
                )
        elif start is None and end is None:
            if not self.is_connected(matrix):
                errors.append(
                    "open cells are disconnected: the maze contains isolated regions"
                )
        elif start is not None or end is not None:
            warnings.append("only one endpoint supplied; reachability was not checked")
        return self._report(errors, warnings)

    @staticmethod
    def _report(errors: List[str], warnings: List[str]) -> Dict[str, Any]:
        return {
            "valid": not errors,
            "errors": errors,
            "warnings": warnings,
            "error_message": "; ".join(errors),
        }
