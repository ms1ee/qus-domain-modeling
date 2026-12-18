"""Maze format and solvability validation."""

from algorithms.bfs_solver import solve_bfs
from algorithms.common import check_maze, normalize_point
from config import PATH_VALUE


class MazeValidator:
    """Validates maze matrices and optional endpoints."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
            * type, emptiness, numeric data type, 2-D shape, values in {0, 1};
            * start/end point format, bounds and that they are on paths;
            * reachability from start to end (when both are given).

        Returns:
            dict with valid (bool), errors (list of str) and error_message (str).
        """
        errors = []
        grid, format_errors = check_maze(maze_matrix)
        errors.extend(format_errors)

        if grid is not None:
            start = None
            end = None
            if start_point is not None:
                start, error = normalize_point(start_point, grid.shape, "start_point")
                if error:
                    errors.append(error)
                elif grid[start] != PATH_VALUE:
                    errors.append(f"start point {list(start)} is a wall")
            if end_point is not None:
                end, error = normalize_point(end_point, grid.shape, "end_point")
                if error:
                    errors.append(error)
                elif grid[end] != PATH_VALUE:
                    errors.append(f"end point {list(end)} is a wall")
            if start is not None and end is not None and not errors:
                outcome = solve_bfs(grid, start, end)
                if not outcome["found_solution"]:
                    errors.append(
                        f"end point {list(end)} is not reachable from start point {list(start)}"
                    )

        return {
            "valid": not errors,
            "errors": errors,
            "error_message": "; ".join(errors) if errors else "maze is valid",
        }
