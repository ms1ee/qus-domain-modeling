"""Maze matrix validation: values, dtype, shape, start/end and reachability."""

from __future__ import annotations

from typing import List, Optional

import numpy as np

from algorithms.common import PATH_VALUE, WALL_VALUE, grid_distances, parse_point


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    allowed_values: List[int] = [PATH_VALUE, WALL_VALUE]

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate a maze.

        Returns {"valid": bool, "error_messages": [str, ...]}.
        """
        errors: List[str] = []

        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                "Incorrect data type: maze_matrix must be a numpy.ndarray, "
                f"got {type(maze_matrix).__name__}"
            )
            return self._result(errors)

        if maze_matrix.size == 0:
            errors.append("Empty maze: maze_matrix contains no elements")
            return self._result(errors)

        if maze_matrix.ndim != 2:
            errors.append(f"Incorrect shape: maze_matrix must be 2-D, got shape {maze_matrix.shape}")

        if maze_matrix.dtype.kind not in "biuf":
            errors.append(f"Incorrect data type: maze_matrix must be numeric, got {maze_matrix.dtype}")
            return self._result(errors)

        if maze_matrix.dtype.kind == "f":
            errors.append(f"Incorrect data type: expected an integer matrix, got {maze_matrix.dtype}")

        invalid_mask = ~np.isin(maze_matrix, self.allowed_values)
        if invalid_mask.any():
            examples = np.unique(maze_matrix[invalid_mask])[:5].tolist()
            errors.append(
                "Invalid values: maze_matrix contains values other than 0 and 1 "
                f"(examples: {examples})"
            )

        if maze_matrix.ndim == 2 and not invalid_mask.any():
            start = self._check_point(maze_matrix, start_point, "start_point", errors)
            end = self._check_point(maze_matrix, end_point, "end_point", errors)
            if start is not None and end is not None and not errors:
                reachable = grid_distances(maze_matrix, start)
                if end not in reachable:
                    errors.append(
                        f"Unreachable: end_point {list(end)} is not reachable from start_point {list(start)}"
                    )

        return self._result(errors)

    @staticmethod
    def _check_point(maze: np.ndarray, point, name: str, errors: List[str]) -> Optional[tuple]:
        if point is None:
            return None
        try:
            coord = parse_point(point, name)
        except ValueError as exc:
            errors.append(f"Invalid {name}: {exc}")
            return None
        rows, cols = maze.shape
        if not (0 <= coord[0] < rows and 0 <= coord[1] < cols):
            errors.append(f"Out of bounds: {name} {list(coord)} is outside shape {(rows, cols)}")
            return None
        if maze[coord] != PATH_VALUE:
            errors.append(f"Wall: {name} {list(coord)} is a wall cell")
            return None
        return coord

    @staticmethod
    def _result(errors: List[str]) -> dict:
        return {"valid": not errors, "error_messages": errors}
