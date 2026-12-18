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
    """Checks maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
            * maze is a non-empty 2D numeric array containing only 0 and 1
              (format and value range) -> errors;
            * optional start/end points are [row, col] pairs inside the maze and
              lie on passages -> errors;
            * the end point is reachable from the start point when both are
              given -> errors;
            * whether all passable cells form one connected region -> warnings
              and the is_connected / components fields.

        Returns:
            dict with valid (bool), errors (list of str), error_message (str),
            warnings (list of str), is_connected (bool), components (int),
            shape (list).
        """
        errors = []
        warnings = []
        try:
            grid = to_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._build(
                [str(exc)], [], is_connected=False, components=0, shape=None
            )

        shape = grid.shape
        start = self._check_point(start_point, shape, "start_point", errors)
        end = self._check_point(end_point, shape, "end_point", errors)

        if start is not None and grid[start] == WALL:
            errors.append(f"start point [{start[0]}, {start[1]}] lies on a wall")
        if end is not None and grid[end] == WALL:
            errors.append(f"end point [{end[0]}, {end[1]}] lies on a wall")

        components = count_components(grid)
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
            errors.append(
                f"no path exists between start [{start[0]}, {start[1]}] "
                f"and end [{end[0]}, {end[1]}]"
            )

        if start is not None and grid[start] != WALL and not passable_neighbors(grid, start):
            warnings.append("start point is isolated (no open neighbours)")

        return self._build(
            errors,
            warnings,
            is_connected=(components == 1),
            components=components,
            shape=list(shape),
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
    def _build(errors, warnings, is_connected, components, shape):
        return {
            "valid": not errors,
            "errors": errors,
            "error_message": "; ".join(errors),
            "warnings": warnings,
            "is_connected": bool(is_connected),
            "components": int(components),
            "shape": shape,
        }
