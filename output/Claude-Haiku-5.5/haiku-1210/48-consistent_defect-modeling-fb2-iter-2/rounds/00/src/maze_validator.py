"""Maze format and reachability validation."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.grid_utils import (
    Coord,
    bfs_distances,
    coord_to_list,
    in_bounds,
    is_open,
    parse_coordinate,
)


class MazeValidator:
    """Checks maze matrices and optional start/end points."""

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze.

        Returns a dict with key valid (bool) and error_messages (list[str]).
        """
        errors: List[str] = []
        if maze_matrix is None:
            errors.append("maze_matrix must not be None")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"incorrect data type: maze_matrix must be a numpy.ndarray, "
                f"got {type(maze_matrix).__name__}"
            )
        else:
            matrix_errors = self._check_matrix(maze_matrix)
            errors.extend(matrix_errors)
            if not matrix_errors:
                errors.extend(self._check_points(maze_matrix, start_point, end_point))
        return {"valid": not errors, "error_messages": errors}

    @staticmethod
    def _check_matrix(matrix: np.ndarray) -> List[str]:
        errors: List[str] = []
        if matrix.size == 0:
            return ["incorrect shape: maze_matrix is empty"]
        if matrix.ndim != 2:
            errors.append(
                f"incorrect shape: maze_matrix must be 2-dimensional, got shape {matrix.shape}"
            )
        if not np.issubdtype(matrix.dtype, np.integer):
            errors.append(
                f"incorrect data type: maze_matrix must have an integer dtype, got {matrix.dtype}"
            )
        if errors:
            return errors
        invalid = ~np.isin(matrix, (0, 1))
        if invalid.any():
            bad_values = np.unique(matrix[invalid])[:5].tolist()
            errors.append(
                f"invalid values: {int(invalid.sum())} cell(s) contain values other than 0 and 1 "
                f"(examples: {bad_values})"
            )
        return errors

    def _check_points(self, matrix: np.ndarray, start_point: Any, end_point: Any) -> List[str]:
        errors: List[str] = []
        start, err = self._check_point(matrix, start_point, "start_point")
        if err:
            errors.append(err)
        end, err = self._check_point(matrix, end_point, "end_point")
        if err:
            errors.append(err)
        if start is not None and end is not None and not errors:
            if start_point is not None and end_point is not None:
                distances = bfs_distances(matrix, start)
                if end not in distances:
                    errors.append(
                        f"end_point {coord_to_list(end)} is not reachable from "
                        f"start_point {coord_to_list(start)}"
                    )
        return errors

    @staticmethod
    def _check_point(matrix: np.ndarray, point: Any, name: str) -> Tuple[Optional[Coord], Optional[str]]:
        if point is None:
            return None, None
        try:
            coord = parse_coordinate(point, name)
        except ValueError as exc:
            return None, str(exc)
        if not in_bounds(matrix, coord):
            return None, f"{name} {coord_to_list(coord)} is out of bounds for matrix shape {matrix.shape}"
        if not is_open(matrix, coord):
            return None, f"{name} {coord_to_list(coord)} is a wall, not a path cell"
        return coord, None
