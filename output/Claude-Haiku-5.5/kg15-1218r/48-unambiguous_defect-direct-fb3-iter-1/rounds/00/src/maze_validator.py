"""Maze matrix validation."""

import numpy as np

from algorithms.common import (
    bfs_distances,
    check_in_bounds,
    count_components,
    normalize_point,
    validate_maze_array,
)


class MazeValidator:
    """Checks maze format, endpoints and connectivity."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix and optional endpoints.

        Returns:
            dict with keys:
                valid (bool), errors (list[str]), message (str),
                connected (bool or None), components (int or None),
                start_point (list or None), end_point (list or None).
        """
        try:
            validate_maze_array(maze_matrix)
        except ValueError as exc:
            return self._build(False, [str(exc)], None, None, None)

        grid = np.asarray(maze_matrix) == 0
        errors = []
        start = self._check_point(start_point, "start_point", grid, errors)
        end = self._check_point(end_point, "end_point", grid, errors)

        components = None
        if not grid.any():
            errors.append("maze contains no passable cells (all values are walls)")
        else:
            components = count_components(grid)
            if components > 1:
                errors.append(
                    f"maze is disconnected: found {components} separate passable regions"
                )
            if start is not None and end is not None:
                dist, _order = bfs_distances(grid, start)
                if end not in dist:
                    errors.append("no path exists between start_point and end_point")

        return self._build(not errors, errors, components, start, end)

    @staticmethod
    def _check_point(point, name, grid, errors):
        if point is None:
            return None
        try:
            normalized = normalize_point(point, name)
            check_in_bounds(normalized, grid.shape, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        if not grid[normalized]:
            errors.append(f"{name} {list(normalized)} is a wall (value 1)")
            return None
        return normalized

    @staticmethod
    def _build(valid, errors, components, start, end):
        return {
            "valid": bool(valid),
            "errors": list(errors),
            "message": "; ".join(errors) if errors else "Maze is valid",
            "connected": None if components is None else components == 1,
            "components": components,
            "start_point": None if start is None else [start[0], start[1]],
            "end_point": None if end is None else [end[0], end[1]],
        }
