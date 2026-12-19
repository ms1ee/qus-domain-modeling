"""Maze format and connectivity validation."""
from algorithms.common import (
    MazeInputError,
    bfs_distances,
    count_components,
    normalize_point,
    validate_grid,
)
from config import WALL


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def __init__(self, check_connectivity=True):
        self.check_connectivity = check_connectivity

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
            * matrix is non-empty, 2-D, integer typed and contains only 0/1;
            * optional start/end points are valid, in bounds and not walls;
            * connectivity: if both points are given they must be connected,
              otherwise all open cells must form a single region.

        Args:
            maze_matrix: Maze to validate (ndarray or nested list).
            start_point: Optional [row, col].
            end_point: Optional [row, col].

        Returns:
            dict: ``valid`` (bool), ``errors`` (list of messages) and
            ``message`` (summary string).
        """
        if maze_matrix is None:
            return self._result(["maze_matrix must not be None"])
        try:
            grid = validate_grid(maze_matrix)
        except MazeInputError as exc:
            return self._result([str(exc)])

        errors = []
        start = end = None
        if start_point is not None:
            try:
                start = normalize_point(start_point, grid.shape, "start_point")
                if grid[start] == WALL:
                    errors.append(f"start_point {list(start)} is located on a wall")
            except MazeInputError as exc:
                errors.append(str(exc))
                start = None
        if end_point is not None:
            try:
                end = normalize_point(end_point, grid.shape, "end_point")
                if grid[end] == WALL:
                    errors.append(f"end_point {list(end)} is located on a wall")
            except MazeInputError as exc:
                errors.append(str(exc))
                end = None

        if self.check_connectivity and not errors:
            if start is not None and end is not None:
                if end not in bfs_distances(grid, start):
                    errors.append(
                        f"no path connects start {list(start)} and end {list(end)}; "
                        "maze is disconnected"
                    )
            else:
                components = count_components(grid)
                if components == 0:
                    errors.append("maze contains no open cells")
                elif components > 1:
                    errors.append(
                        f"maze is disconnected: {components} separate open regions found"
                    )
        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {
            "valid": not errors,
            "errors": errors,
            "message": "maze is valid" if not errors else "; ".join(errors),
        }
