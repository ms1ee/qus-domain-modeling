"""Maze format and connectivity validation."""

from typing import Any, Dict, List

import numpy as np

from algorithms.common import (
    OPEN_VALUE,
    check_maze_matrix,
    check_point_bounds,
    count_open_regions,
    is_reachable,
    normalize_point,
)


class MazeValidator:
    """Checks maze matrices and optional start/end points."""

    def __init__(self, strict_mode: bool = False) -> None:
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze.

        Returns a dictionary with:
            valid (bool), errors (list[str]), error_messages (list[str]).
        Checks performed:
            * matrix type, dimensions, emptiness, numeric dtype and value range (0/1)
            * strict mode: dtype must be uint8
            * start/end points: format, bounds and that they are open cells
            * connectivity: start and end must be connected when both are given;
              otherwise all open cells must form a single region
        """
        errors: List[str] = []
        try:
            format_error = check_maze_matrix(maze_matrix)
            if format_error is not None:
                errors.append(format_error)
            else:
                if self.strict_mode and maze_matrix.dtype != np.uint8:
                    errors.append(f"Strict mode requires dtype uint8, got {maze_matrix.dtype}.")
                points = {}
                for name, raw in (("start_point", start_point), ("end_point", end_point)):
                    if raw is None:
                        continue
                    try:
                        point = normalize_point(raw, name)
                        check_point_bounds(point, maze_matrix.shape, name)
                    except (TypeError, ValueError) as exc:
                        errors.append(str(exc))
                        continue
                    if maze_matrix[point] != OPEN_VALUE:
                        errors.append(f"{name} {list(point)} is a wall; it must be an open cell (0).")
                    else:
                        points[name] = point

                if not errors:
                    if "start_point" in points and "end_point" in points:
                        if not is_reachable(maze_matrix, points["start_point"], points["end_point"]):
                            errors.append(
                                "No path exists between start_point and end_point; the maze is disconnected."
                            )
                    elif start_point is None and end_point is None:
                        regions = count_open_regions(maze_matrix)
                        if regions == 0:
                            errors.append("Maze contains no open cells.")
                        elif regions > 1:
                            errors.append(
                                f"Maze is disconnected: found {regions} separate open regions."
                            )
        except Exception as exc:  # pragma: no cover - defensive guard
            errors.append(f"Unexpected validation error: {exc}")

        return {
            "valid": not errors,
            "errors": errors,
            "error_messages": list(errors),
        }
