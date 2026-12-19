"""Maze format and connectivity validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import (
    check_endpoint,
    count_components,
    flood_fill,
)


@dataclass
class ValidationResult:
    """Validation outcome with human-readable error messages."""

    is_valid: bool
    error_messages: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.is_valid,
            "is_valid": self.is_valid,
            "error_messages": list(self.error_messages),
            "error": "; ".join(self.error_messages) if self.error_messages else None,
        }


def check_format(maze_matrix: Any) -> Tuple[Optional[np.ndarray], Optional[str]]:
    """Strict format check for a maze matrix.

    Requirements: numpy.ndarray, non-empty, 2-dimensional, integer dtype
    (uint8 expected), values only 0 (path) or 1 (wall).

    Returns (matrix_uint8, None) on success or (None, error_message).
    """
    if maze_matrix is None:
        return None, "maze matrix is None"
    if not isinstance(maze_matrix, np.ndarray):
        return None, (
            "maze matrix must be a numpy.ndarray, got "
            f"{type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        return None, "maze matrix is empty"
    if maze_matrix.ndim != 2:
        return None, (
            "maze matrix must be 2-dimensional, got "
            f"{maze_matrix.ndim} dimensions"
        )
    if maze_matrix.dtype.kind not in ("i", "u"):
        return None, (
            "maze matrix has an incorrect data type "
            f"{maze_matrix.dtype}; an integer type (uint8) with values 0/1 is required"
        )
    invalid = ~np.isin(maze_matrix, [0, 1])
    if np.any(invalid):
        bad = np.unique(maze_matrix[invalid])
        return None, (
            "maze matrix contains invalid values "
            f"{bad.tolist()}; only 0 (path) and 1 (wall) are allowed"
        )
    return maze_matrix.astype(np.uint8), None


class MazeValidator:
    """Checks maze matrices for format errors, endpoints and connectivity."""

    name = "MazeValidator"

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze.

        Returns:
            dict with key ``valid`` (bool), ``error_messages`` (list[str]) and
            ``error`` (combined message or None).
        """
        errors: List[str] = []
        try:
            matrix, error = check_format(maze_matrix)
            if error is not None:
                errors.append(error)
                return ValidationResult(False, errors).to_dict()

            rows, cols = matrix.shape
            grid = matrix.tolist()

            start = None
            end = None
            if start_point is not None:
                start, error = check_endpoint(matrix, start_point, "start point")
                if error is not None:
                    errors.append(error)
                    start = None
            if end_point is not None:
                end, error = check_endpoint(matrix, end_point, "end point")
                if error is not None:
                    errors.append(error)
                    end = None

            open_count = sum(row.count(0) for row in grid)
            if open_count == 0:
                errors.append("maze contains no open path cells")
            else:
                components = count_components(grid, rows, cols)
                if components > 1:
                    errors.append(
                        f"maze is disconnected: found {components} separate open regions"
                    )
                if start is not None and end is not None:
                    if end not in flood_fill(grid, rows, cols, start):
                        errors.append("end point is not reachable from start point")
        except Exception as exc:
            errors.append(f"unexpected validation error: {exc}")

        return ValidationResult(len(errors) == 0, errors).to_dict()
