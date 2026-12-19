"""Maze validation: format, values, endpoints and connectivity."""

from algorithms.common import (
    MazeError,
    bfs_distances,
    check_point_in_maze,
    coerce_maze,
    count_components,
    parse_point,
)
from config import PATH


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Args:
            maze_matrix: numpy array or list; must be 2-D numeric with values 0/1.
            start_point: optional [row, col] that must be an open cell in bounds.
            end_point: optional [row, col] that must be an open cell in bounds.

        Returns:
            dict with keys: valid (bool), errors (list of str), message (str),
            info (dict with shape, open_cells, components, shortest_path_length).
        """
        errors = []
        info = {}
        try:
            maze = coerce_maze(maze_matrix)
        except MazeError as exc:
            errors.append(str(exc))
            return self._result(errors, info)

        rows, cols = maze.shape
        info["shape"] = [int(rows), int(cols)]
        open_cells = int(max(0, (maze == PATH).sum()))
        info["open_cells"] = open_cells

        if open_cells == 0:
            errors.append("maze contains no open path cells")
        else:
            components = count_components(maze)
            info["components"] = components
            if components > 1:
                errors.append(
                    f"maze is disconnected: found {components} separate open regions"
                )

        start = self._check_optional_point(maze, start_point, "start_point", errors)
        end = self._check_optional_point(maze, end_point, "end_point", errors)

        if start is not None and end is not None and open_cells > 0:
            dist = bfs_distances(maze, start)
            if dist[end] < 0:
                errors.append("end_point is not reachable from start_point")
            else:
                info["shortest_path_length"] = int(dist[end]) + 1
        return self._result(errors, info)

    @staticmethod
    def _check_optional_point(maze, point, name, errors):
        if point is None:
            return None
        try:
            parsed = parse_point(point, name)
            check_point_in_maze(maze, parsed, name)
            return parsed
        except MazeError as exc:
            errors.append(str(exc))
            return None

    @staticmethod
    def _result(errors, info):
        valid = not errors
        message = "maze is valid" if valid else "; ".join(errors)
        return {"valid": valid, "errors": list(errors), "message": message, "info": info}
