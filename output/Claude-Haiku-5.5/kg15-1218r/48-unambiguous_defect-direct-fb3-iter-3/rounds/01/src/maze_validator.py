"""Maze matrix validation."""

from algorithms.common import (
    as_maze_array,
    bfs_distances,
    check_point_in_maze,
    count_open_components,
)
from config import WALL_VALUE


class MazeValidator:
    """Validate maze matrices, optional endpoints and connectivity."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Args:
            maze_matrix: maze array-like (must be 2D, numeric, values 0/1).
            start_point: optional [row, col] start.
            end_point: optional [row, col] end.

        Returns:
            dict with:
              valid (bool) and status ("valid" / "invalid"),
              errors (list of str), error_message (str), message (str),
              error (str or None, first error), maze_shape (list or None).
        """
        try:
            maze = as_maze_array(maze_matrix)
        except ValueError as exc:
            return self._result(False, [f"Invalid maze format: {exc}"], None)
        except Exception as exc:  # defensive: never crash the caller
            return self._result(False, [f"Invalid maze format: unexpected error: {exc}"], None)

        errors = []
        start = None
        end = None
        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                p = check_point_in_maze(maze, point, name)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            except Exception as exc:
                errors.append(f"{name} is invalid: {exc}")
                continue
            if maze[p[0], p[1]] == WALL_VALUE:
                errors.append(f"{name} {p} is a wall cell")
            elif name == "start_point":
                start = p
            else:
                end = p

        try:
            components = count_open_components(maze)
            if components == 0:
                errors.append("maze contains no open (path) cells")
            elif components > 1:
                errors.append(
                    f"maze is disconnected: found {components} separate open regions"
                )

            if start is not None and end is not None and components > 0:
                dist = bfs_distances(maze, start)
                if dist[end[0], end[1]] < 0:
                    errors.append(
                        f"end_point {end} is not reachable from start_point {start}"
                    )
        except Exception as exc:  # defensive
            errors.append(f"connectivity check failed: {exc}")

        return self._result(not errors, errors, list(maze.shape))

    @staticmethod
    def _result(valid, errors, shape):
        error_message = "; ".join(errors)
        if valid:
            message = "Maze is valid"
        else:
            message = f"Maze validation failed: {error_message}"
        return {
            "valid": bool(valid),
            "status": "valid" if valid else "invalid",
            "errors": list(errors),
            "error_message": error_message,
            "message": message,
            "error": errors[0] if errors else None,
            "maze_shape": shape,
        }
