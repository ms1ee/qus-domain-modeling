"""Maze format and connectivity validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from algorithms.common import (
    check_endpoint,
    check_matrix,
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
            matrix, error = check_matrix(maze_matrix)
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
