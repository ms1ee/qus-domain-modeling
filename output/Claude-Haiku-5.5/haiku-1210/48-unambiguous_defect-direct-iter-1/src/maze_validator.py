"""Maze matrix, endpoint and path validation."""

import numpy as np

from algorithms.common import bfs_distances, check_in_bounds, parse_point


class MazeValidator:
    """Validates maze matrices and optional start/end points.

    Matrix convention: 0 = path (open), 1 = wall.
    """

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Full validation, including connectivity of all open cells.

        Returns:
            dict with keys: valid (bool), errors (list[str]), message (str),
            connected (bool), rows, cols, open_cells, wall_cells.
        """
        return self.check(maze_matrix, start_point, end_point, require_connected=True)

    def check(self, maze_matrix, start_point=None, end_point=None, require_connected=True):
        """Validation with a switch for the connectivity requirement."""
        report = {
            "valid": False,
            "errors": [],
            "message": "",
            "connected": False,
            "rows": None,
            "cols": None,
            "open_cells": 0,
            "wall_cells": 0,
        }
        errors = report["errors"]
        try:
            arr = self._check_matrix(maze_matrix, report)
            if arr is not None:
                open_mask = arr == 0
                report["open_cells"] = int(np.sum(open_mask))
                report["wall_cells"] = int(np.sum(~open_mask))
                if start_point is not None:
                    self._check_point(start_point, arr.shape, "start_point", open_mask, errors)
                if end_point is not None:
                    self._check_point(end_point, arr.shape, "end_point", open_mask, errors)
                self._check_connectivity(open_mask, require_connected, report)
        except Exception as exc:  # last-resort guard: never crash the caller
            errors.append(f"unexpected validation failure: {exc}")

        report["valid"] = not errors
        report["message"] = "Maze is valid." if report["valid"] else "; ".join(errors)
        return report

    def validate_path(self, maze_matrix, path, start_point=None, end_point=None):
        """Check that path is a legal walk of open cells between the endpoints.

        Returns:
            dict with keys valid (bool), errors (list[str]) and message (str).
        """
        report = self.check(maze_matrix, require_connected=False)
        errors = list(report["errors"])
        if not errors:
            try:
                arr = np.asarray(maze_matrix)
                open_mask = arr == 0
                if not path or not isinstance(path, (list, tuple)):
                    errors.append("path must be a non-empty list of [row, col] coordinates")
                else:
                    points = []
                    for index, node in enumerate(path):
                        point = parse_point(node, f"path[{index}]")
                        check_in_bounds(point, arr.shape, f"path[{index}]")
                        if not open_mask[point]:
                            errors.append(f"path[{index}] {list(point)} is a wall cell")
                        points.append(point)
                    for i in range(1, len(points)):
                        a, b = points[i - 1], points[i]
                        if abs(a[0] - b[0]) + abs(a[1] - b[1]) != 1:
                            errors.append(
                                f"path step {i - 1}->{i} is not a single adjacent move: "
                                f"{list(a)} -> {list(b)}"
                            )
                            break
                    if start_point is not None and points and points[0] != parse_point(start_point, "start_point"):
                        errors.append("path does not begin at start_point")
                    if end_point is not None and points and points[-1] != parse_point(end_point, "end_point"):
                        errors.append("path does not end at end_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        valid = not errors
        return {
            "valid": valid,
            "errors": errors,
            "message": "Path is valid." if valid else "; ".join(errors),
        }

    # ------------------------------------------------------------------ helpers

    def _check_matrix(self, maze_matrix, report):
        errors = report["errors"]
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:
            errors.append(f"maze matrix cannot be converted to an array: {exc}")
            return None
        if arr.dtype.kind not in "biuf":
            errors.append(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
            return None
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return None
        if arr.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
            return None
        report["rows"], report["cols"] = int(arr.shape[0]), int(arr.shape[1])
        if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
            errors.append("maze matrix contains NaN or infinite values")
            return None
        bad = ~np.isin(arr, [0, 1])
        if np.any(bad):
            errors.append(
                f"maze matrix contains {int(np.sum(bad))} value(s) other than 0 (path) and 1 (wall)"
            )
            return None
        return arr

    def _check_point(self, point, shape, name, open_mask, errors):
        try:
            p = parse_point(point, name)
            check_in_bounds(p, shape, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        if not open_mask[p]:
            errors.append(f"{name} {list(p)} is a wall cell")
        return p

    def _check_connectivity(self, open_mask, require_connected, report):
        errors = report["errors"]
        open_total = int(np.sum(open_mask))
        if open_total == 0:
            errors.append("maze contains no open path cells")
            return
        seed = tuple(int(v) for v in np.argwhere(open_mask)[0])
        reached = len(bfs_distances(open_mask, seed))
        report["connected"] = reached == open_total
        if not report["connected"] and require_connected:
            errors.append(
                f"maze is disconnected: only {reached} of {open_total} open cells "
                f"are reachable from {list(seed)}"
            )
