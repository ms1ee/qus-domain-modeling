"""Maze format and consistency validation."""

from algorithms.common import (
    count_components,
    normalize_point,
    passable_neighbors,
    reachable_cells,
    to_maze_array,
)
from config import WALL


class MazeValidator:
    """Checks maze matrices and optional start/end points.

    Errors (make ``valid`` False):
        * format problems: non-numeric, empty, not 2D, values other than 0/1;
        * malformed or out-of-bounds start/end coordinates;
        * a start and end on passages that cannot reach each other.

    Warnings (do not affect ``valid``):
        * start/end located on a wall;
        * disconnected passable regions in the maze;
        * an isolated start point.
    """

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with valid (bool), format_valid (bool), connectivity_valid (bool),
            errors (list of str), error_message (str), warnings (list of str),
            is_connected (bool), components (int), shape (list).
        """
        errors = []
        warnings = []
        try:
            grid = to_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._build(
                [str(exc)], [], is_connected=False, components=0, shape=None,
                format_valid=False,
            )

        shape = grid.shape
        start = self._check_point(start_point, shape, "start_point", errors)
        end = self._check_point(end_point, shape, "end_point", errors)

        if start is not None and grid[start] == WALL:
            warnings.append(f"start point [{start[0]}, {start[1]}] lies on a wall")
        if end is not None and grid[end] == WALL:
            warnings.append(f"end point [{end[0]}, {end[1]}] lies on a wall")

        components = count_components(grid)
        connected = components == 1
        if components == 0:
            warnings.append("maze has no passable cells")
        elif components > 1:
            warnings.append(
                f"maze is disconnected: found {components} separate passable regions"
            )

        if (
            start is not None
            and end is not None
            and grid[start] != WALL
            and grid[end] != WALL
            and end not in reachable_cells(grid, start)
        ):
            detail = "maze is disconnected and " if components > 1 else ""
            errors.append(
                f"{detail}no path exists between start [{start[0]}, {start[1]}] "
                f"and end [{end[0]}, {end[1]}]"
            )

        if start is not None and grid[start] != WALL and not passable_neighbors(grid, start):
            warnings.append("start point is isolated (no open neighbours)")

        return self._build(
            errors,
            warnings,
            is_connected=connected,
            components=components,
            shape=list(shape),
            format_valid=True,
        )

    @staticmethod
    def _check_point(point, shape, name, errors):
        if point is None:
            return None
        try:
            return normalize_point(point, shape, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None

    @staticmethod
    def _build(errors, warnings, is_connected, components, shape, format_valid):
        return {
            "valid": not errors and format_valid,
            "format_valid": bool(format_valid),
            "connectivity_valid": bool(is_connected),
            "errors": errors,
            "error_message": "; ".join(errors),
            "warnings": warnings,
            "is_connected": bool(is_connected),
            "components": int(components),
            "shape": shape,
        }
