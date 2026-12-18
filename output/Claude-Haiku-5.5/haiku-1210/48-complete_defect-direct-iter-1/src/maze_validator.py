"""Maze validation: format checks, endpoint checks and connectivity checks."""

from algorithms.common import (
    WALL_VALUE,
    connected_components,
    parse_point,
    validate_maze,
)
from algorithms.common import PATH_VALUE


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Args:
            maze_matrix: 2-D array-like with values 0 (open) and 1 (wall).
            start_point: optional [row, col].
            end_point: optional [row, col].

        Returns:
            dict with:
                valid (bool): True when there are no errors.
                errors (list[str]): descriptive error messages.
                warnings (list[str]): non-fatal observations.
                error_message (str): errors joined into one string.
                open_cells, components, fully_connected, start_end_connected.
        """
        errors = []
        warnings = []
        info = {
            "open_cells": None,
            "components": None,
            "fully_connected": None,
            "start_end_connected": None,
        }

        try:
            maze = validate_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return self._build_result(errors, warnings, info)

        open_cells = int((maze == PATH_VALUE).sum())
        info["open_cells"] = open_cells
        if open_cells == 0:
            errors.append("maze contains no open cells (value 0)")
            return self._build_result(errors, warnings, info)

        start = None
        end = None
        if start_point is not None:
            try:
                start = parse_point(start_point, "start_point", maze.shape)
                if maze[start] == WALL_VALUE:
                    errors.append(f"start_point {list(start)} is a wall")
                    start = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = parse_point(end_point, "end_point", maze.shape)
                if maze[end] == WALL_VALUE:
                    errors.append(f"end_point {list(end)} is a wall")
                    end = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))

        labels, count = connected_components(maze)
        info["components"] = int(count)
        info["fully_connected"] = bool(count == 1)

        if start is not None and end is not None:
            connected = bool(labels[start] == labels[end])
            info["start_end_connected"] = connected
            if not connected:
                errors.append(
                    f"no path connects start_point {list(start)} and end_point {list(end)}"
                )
            if count > 1:
                warnings.append(f"maze has {count} disconnected open regions")
        elif count > 1:
            errors.append(
                f"maze is disconnected: found {count} separate open regions "
                "(connectivity check failed)"
            )

        return self._build_result(errors, warnings, info)

    @staticmethod
    def _build_result(errors, warnings, info):
        result = {
            "valid": len(errors) == 0,
            "errors": list(errors),
            "warnings": list(warnings),
            "error_message": "; ".join(errors),
        }
        result.update(info)
        return result
