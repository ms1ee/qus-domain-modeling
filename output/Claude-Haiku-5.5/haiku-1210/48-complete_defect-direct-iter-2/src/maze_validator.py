"""Maze validation: matrix format, endpoint bounds and reachability."""

from algorithms.common import bfs_distances, check_point_in_maze, inspect_maze
from config import WALL


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and, optionally, its start and end points.

        Checks performed:
            * matrix is non-empty, 2-D, numeric (integer) and contains only 0/1;
            * start_point and end_point (if given) are integer [row, col] pairs
              inside the maze and lie on open cells;
            * end_point is reachable from start_point when both are given.

        Returns:
            dict with keys valid (bool), errors (list of str) and message (str).
        """
        maze, errors = inspect_maze(maze_matrix)
        if errors:
            return self._result(errors)

        problems = []
        start = self._check_endpoint(maze, start_point, "start_point", problems)
        end = self._check_endpoint(maze, end_point, "end_point", problems)

        if not problems and start is not None and end is not None:
            dist = bfs_distances(maze, start)
            if dist[end] < 0:
                problems.append(
                    "end_point is not reachable from start_point (maze is disconnected)"
                )
        return self._result(problems)

    @staticmethod
    def _check_endpoint(maze, point, name, problems):
        if point is None:
            return None
        try:
            coord = check_point_in_maze(maze, point, name)
        except (TypeError, ValueError) as exc:
            problems.append(str(exc))
            return None
        if maze[coord] == WALL:
            problems.append(f"{name} [{coord[0]}, {coord[1]}] is a wall")
            return None
        return coord

    @staticmethod
    def _result(errors):
        valid = not errors
        return {
            "valid": valid,
            "errors": list(errors),
            "message": "Maze is valid" if valid else "; ".join(errors),
        }
