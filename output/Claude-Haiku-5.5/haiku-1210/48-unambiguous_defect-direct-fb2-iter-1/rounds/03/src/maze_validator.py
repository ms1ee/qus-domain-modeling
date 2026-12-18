"""Maze matrix validation: format, endpoints and connectivity checks."""

from typing import Any, Dict, List, Optional

from config import PATH, WALL
from core_utils import bfs_distances, check_maze_matrix, count_regions, in_bounds, to_coordinate


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix: Any, start_point: Optional[Any] = None,
                 end_point: Optional[Any] = None) -> Dict[str, Any]:
        """Validate a maze.

        Returns dict with: valid (bool), errors (list of str), error_message (str,
        empty when valid), start_point and end_point (validated lists or None).
        """
        try:
            maze = check_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return {"valid": False, "errors": [str(exc)], "error_message": str(exc),
                    "start_point": None, "end_point": None}

        errors: List[str] = []
        start = end = None

        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                coord = to_coordinate(point, name)
            except TypeError as exc:
                errors.append(str(exc))
                continue
            if not in_bounds(maze, coord):
                errors.append(f"{name} {list(coord)} is out of bounds for maze shape {maze.shape}")
            elif maze[coord] == WALL:
                errors.append(f"{name} {list(coord)} is a wall")
            else:
                if name == "start_point":
                    start = coord
                else:
                    end = coord

        open_cells = int((maze == PATH).sum())
        if open_cells == 0:
            errors.append("maze contains no open paths")
        else:
            regions = count_regions(maze)
            if regions > 1:
                errors.append(f"maze is disconnected: found {regions} separate open regions")
            if start is not None and end is not None:
                if end not in bfs_distances(maze, start):
                    errors.append("no path exists between start_point and end_point")

        return {
            "valid": not errors,
            "errors": errors,
            "error_message": "; ".join(errors),
            "start_point": list(start) if start is not None else None,
            "end_point": list(end) if end is not None else None,
        }
