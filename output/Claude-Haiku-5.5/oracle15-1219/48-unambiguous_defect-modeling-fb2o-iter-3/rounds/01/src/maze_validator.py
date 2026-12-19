"""Maze validation: format checks, coordinate checks and connectivity."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np

from algorithms.base import bfs_distances, count_components, matrix_errors, parse_point


@dataclass
class ValidationResult:
    is_valid: bool
    error_messages: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "valid": self.is_valid,
            "is_valid": self.is_valid,
            "error_messages": list(self.error_messages),
        }


class MazeValidator:
    """Checks maze matrices and optional start/end points."""

    def __init__(self, check_connectivity: bool = True) -> None:
        self.check_connectivity = bool(check_connectivity)

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate a maze.

        Returns:
            dict with key "valid" (bool), "is_valid" (bool) and
            "error_messages" (list of str describing every problem found).
        """
        arr, matrix_errs = matrix_errors(maze_matrix)
        if matrix_errs or arr is None:
            return ValidationResult(False, matrix_errs).to_dict()

        errors: List[str] = []
        start = None
        end = None
        if start_point is not None:
            try:
                start = parse_point(start_point, "start_point", arr.shape)
            except ValueError as exc:
                errors.append(str(exc))
            else:
                if arr[start] != 0:
                    errors.append(f"start_point {list(start)} is a wall")
                    start = None
        if end_point is not None:
            try:
                end = parse_point(end_point, "end_point", arr.shape)
            except ValueError as exc:
                errors.append(str(exc))
            else:
                if arr[end] != 0:
                    errors.append(f"end_point {list(end)} is a wall")
                    end = None

        open_count = int(np.count_nonzero(arr == 0))
        if open_count == 0:
            errors.append("maze has no open (path) cells")

        if self.check_connectivity and not errors and open_count > 0:
            if start is not None and end is not None:
                dist = bfs_distances(arr, start)
                if dist[end] < 0:
                    errors.append(
                        f"end_point {list(end)} is not reachable from start_point "
                        f"{list(start)}: maze is disconnected"
                    )
            else:
                regions = count_components(arr)
                if regions > 1:
                    errors.append(
                        f"maze is disconnected: found {regions} separate open regions"
                    )

        return ValidationResult(not errors, errors).to_dict()
