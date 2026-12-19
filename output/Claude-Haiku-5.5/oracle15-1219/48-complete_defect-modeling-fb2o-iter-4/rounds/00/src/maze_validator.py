"""Maze matrix validation: format, value range, endpoints and connectivity."""

import numpy as np

from algorithms.common import count_open_components, normalize_point


class MazeValidator:
    """Validates maze matrices and reports descriptive error messages."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix and optional endpoints.

        Returns:
            dict with:
                valid (bool): True when no errors were found.
                error_messages (list[str]): descriptions of all problems found.
                is_connected (bool): True when all open cells form one region.
                shape (list[int] or None): shape of the matrix if available.
        """
        errors = []
        result = {"valid": False, "error_messages": errors, "is_connected": False, "shape": None}

        if maze_matrix is None:
            errors.append("maze matrix is None")
            return result
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"maze matrix cannot be converted to an array: {exc}")
            return result
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return result
        result["shape"] = list(arr.shape)
        if arr.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
            return result
        if arr.dtype.kind not in "biuf":
            errors.append(f"maze matrix contains non-numeric data (dtype {arr.dtype})")
            return result
        invalid = ~np.isin(arr, [0, 1])
        if np.any(invalid):
            bad_values = np.unique(arr[invalid])[:5].tolist()
            errors.append(f"maze matrix values must be 0 or 1; found invalid values {bad_values}")
            return result

        grid = arr.astype(np.uint8)
        open_mask = grid == 0
        if not np.any(open_mask):
            errors.append("maze has no open cells")
            return result

        components = count_open_components(open_mask)
        result["is_connected"] = components == 1
        if components > 1:
            errors.append(f"maze is disconnected: found {components} separate open regions")

        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                coord = normalize_point(point, grid.shape, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if not open_mask[coord]:
                errors.append(f"{name} {list(coord)} lies on a wall")

        result["valid"] = not errors
        return result
