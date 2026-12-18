"""Maze format and connectivity validation."""

from algorithms.common import (
    check_maze,
    count_components,
    count_open,
    to_point,
)
from config import PATH, WALL


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with keys:
          valid (bool), errors (list[str]), error (str or None: all errors joined),
          details (dict with shape and cell counts when available).
        """
        errors = []
        details = {}
        result = {"valid": False, "errors": errors, "error": None, "details": details}

        try:
            maze = check_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return self._finish(result)

        height, width = maze.shape
        open_cells = count_open(maze)
        details.update(
            shape=[height, width],
            total_cells=int(maze.size),
            open_cells=open_cells,
            wall_cells=int(maze.size - open_cells),
        )

        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                coords = to_point(point, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if not (0 <= coords[0] < height and 0 <= coords[1] < width):
                errors.append(
                    f"{name} {list(coords)} is out of bounds for maze of shape {height}x{width}"
                )
            elif maze[coords] == WALL:
                errors.append(f"{name} {list(coords)} is a wall")

        if open_cells == 0:
            errors.append("maze contains no open cells")
        else:
            components = count_components(maze)
            details["connected_regions"] = components
            if components > 1:
                errors.append(
                    f"maze is disconnected: found {components} separate open regions"
                )

        return self._finish(result)

    @staticmethod
    def _finish(result):
        result["valid"] = not result["errors"]
        result["error"] = "; ".join(result["errors"]) if result["errors"] else None
        return result
