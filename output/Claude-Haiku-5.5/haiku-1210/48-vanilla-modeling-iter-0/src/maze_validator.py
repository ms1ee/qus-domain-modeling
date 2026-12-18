"""Maze format and connectivity validation."""

import numpy as np

from algorithms.common import (check_in_bounds, count_components, coordinate_from_input,
                               flood_fill, to_open_map)


class MazeValidator:
    """Checks maze matrices for format errors and connectivity problems."""

    REQUIRED_DTYPE = np.dtype(np.uint8)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with keys:
              valid (bool), error_messages (list[str]), is_connected (bool),
              component_count (int), shape (list or None).
        """
        errors = []
        result = {
            "valid": False,
            "error_messages": errors,
            "is_connected": False,
            "component_count": 0,
            "shape": None,
        }

        if maze_matrix is None:
            errors.append("maze_matrix is None; a numpy.ndarray is required")
            return result
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"incorrect data type: expected numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return result

        result["shape"] = list(maze_matrix.shape)
        if maze_matrix.size == 0:
            errors.append("maze matrix is empty")
            return result
        if maze_matrix.ndim != 2:
            errors.append(
                f"incorrect shape {tuple(maze_matrix.shape)}: maze must be 2-dimensional"
            )
            return result

        dtype = maze_matrix.dtype
        if not (dtype == np.bool_ or np.issubdtype(dtype, np.integer)):
            errors.append(f"incorrect data type {dtype}: expected numeric uint8 matrix")
            return result
        if dtype != self.REQUIRED_DTYPE:
            errors.append(f"incorrect data type {dtype}: expected uint8")

        invalid = ~((maze_matrix == 0) | (maze_matrix == 1))
        invalid_count = int(np.count_nonzero(invalid))
        if invalid_count:
            errors.append(
                f"matrix contains {invalid_count} non-0/non-1 value(s); maze values must be 0 or 1"
            )
            result["valid"] = False
            return result

        open_map = to_open_map(maze_matrix)
        shape = maze_matrix.shape
        if not any(any(row) for row in open_map):
            errors.append("maze contains no open paths")

        components = count_components(open_map)
        result["component_count"] = components
        result["is_connected"] = components == 1

        start = self._parse_point(start_point, "start_point", shape, open_map, errors)
        end = self._parse_point(end_point, "end_point", shape, open_map, errors)

        if start_point is None and end_point is None:
            if components > 1:
                errors.append(
                    f"maze is disconnected: open paths form {components} separate regions"
                )
        elif start is not None and end is not None:
            if end not in flood_fill(open_map, start):
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)}"
                )

        result["valid"] = len(errors) == 0
        return result

    @staticmethod
    def _parse_point(point, name, shape, open_map, errors):
        if point is None:
            return None
        try:
            coord = coordinate_from_input(point, name)
            check_in_bounds(coord, shape, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        if not open_map[coord[0]][coord[1]]:
            errors.append(f"{name} {list(coord)} is a wall")
            return None
        return coord
