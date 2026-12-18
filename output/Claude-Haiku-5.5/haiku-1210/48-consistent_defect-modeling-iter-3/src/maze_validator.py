"""Maze format validation."""

from __future__ import annotations

from typing import List

import numpy as np

from maze_utils import check_endpoint, is_reachable, parse_coordinate


class MazeValidator:
    """Checks maze matrices for format errors and optional start/end reachability."""

    def __init__(self) -> None:
        self.allowed_values = {0, 1}

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Return {"valid": bool, "error_messages": [str, ...]}."""
        errors: List[str] = []

        if maze_matrix is None:
            errors.append("maze matrix is None")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"incorrect data type: maze matrix must be numpy.ndarray, got {type(maze_matrix).__name__}"
            )
        elif maze_matrix.size == 0:
            errors.append("maze matrix is empty")
        else:
            if maze_matrix.ndim != 2:
                errors.append(
                    f"incorrect shape: maze matrix must be 2-dimensional, got shape {maze_matrix.shape}"
                )
            if maze_matrix.dtype.kind not in ("i", "u"):
                errors.append(
                    f"incorrect data type: expected an integer matrix, got {maze_matrix.dtype}"
                )
            if maze_matrix.dtype.kind in ("b", "i", "u", "f"):
                invalid = np.unique(maze_matrix[~np.isin(maze_matrix, [0, 1])])
                if invalid.size:
                    errors.append(
                        "invalid values: matrix contains values other than 0 and 1 "
                        f"(e.g. {invalid[:5].tolist()})"
                    )

        grid_ok = (
            isinstance(maze_matrix, np.ndarray)
            and maze_matrix.ndim == 2
            and maze_matrix.size > 0
            and maze_matrix.dtype.kind in ("b", "i", "u", "f")
        )
        if grid_ok:
            start_coord = end_coord = None
            for label, point in (("start point", start_point), ("end point", end_point)):
                if point is None:
                    continue
                try:
                    parse_coordinate(point, label)
                except ValueError as exc:
                    errors.append(str(exc))
                    continue
                coord, error = check_endpoint(maze_matrix, point, label)
                if error is not None:
                    errors.append(error)
                elif label == "start point":
                    start_coord = coord
                else:
                    end_coord = coord
            if start_coord is not None and end_coord is not None:
                if not is_reachable(maze_matrix, start_coord, end_coord):
                    errors.append(
                        f"maze is not reachable: no path from start {list(start_coord)} "
                        f"to end {list(end_coord)}"
                    )

        return {"valid": len(errors) == 0, "error_messages": errors}
