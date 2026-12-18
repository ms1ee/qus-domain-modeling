"""Maze format and solvability validation."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import (
    check_point,
    count_open_components,
    reachable_nodes,
)


class MazeValidator:
    """Validate maze matrices and their start/end points."""

    def check_format(self, maze_matrix) -> List[str]:
        """Return a list of format error descriptions (empty when the format is valid)."""
        if not isinstance(maze_matrix, np.ndarray):
            return [
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            ]
        errors: List[str] = []
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
        if maze_matrix.ndim != 2:
            errors.append(f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}")
        if maze_matrix.dtype != np.uint8:
            errors.append(f"maze_matrix must have dtype uint8, got {maze_matrix.dtype}")
        numeric = np.issubdtype(maze_matrix.dtype, np.number) or maze_matrix.dtype == np.bool_
        if not numeric:
            errors.append("maze_matrix must contain numeric values")
        elif maze_matrix.size > 0:
            bad = ~np.isin(maze_matrix, (0, 1))
            if bad.any():
                values = np.unique(maze_matrix[bad])[:5].tolist()
                errors.append(f"maze_matrix contains values other than 0 and 1, e.g. {values}")
        return errors

    def validate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Validate format, endpoints and connectivity.

        Rules:
          * format must be valid (ndarray, 2-D, uint8, values only 0/1, non-empty);
          * if both start and end are given, end must be reachable from start;
          * otherwise all open cells must form a single connected region.

        Returns a dict with ``valid`` (bool), ``errors`` (list of messages),
        ``error_message`` (joined messages, empty if valid), ``format_valid``,
        ``connected``, ``component_count`` and ``reachable`` (None if not checked).
        """
        errors = self.check_format(maze_matrix)
        if errors:
            return self._result(False, errors, format_valid=False, connected=False,
                                component_count=0, reachable=None)

        maze = np.asarray(maze_matrix)
        component_count = count_open_components(maze)
        connected = component_count == 1
        reachable: Optional[bool] = None

        if component_count == 0:
            errors.append("maze has no open (0) cells")

        start = end = None
        try:
            if start_point is not None:
                start = check_point(maze, start_point, "start_point")
            if end_point is not None:
                end = check_point(maze, end_point, "end_point")
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))

        if not errors:
            if start is not None and end is not None:
                reachable = end in reachable_nodes(maze, start)
                if not reachable:
                    errors.append(
                        f"end point {list(end)} is not reachable from start point {list(start)}"
                    )
            elif not connected and component_count > 1:
                errors.append(
                    f"maze is disconnected: found {component_count} separate open regions"
                )

        return self._result(not errors, errors, format_valid=True, connected=connected,
                            component_count=component_count, reachable=reachable)

    @staticmethod
    def _result(valid: bool, errors: List[str], **extra) -> Dict[str, Any]:
        result = {
            "valid": bool(valid),
            "errors": list(errors),
            "error_message": "; ".join(errors),
        }
        result.update(extra)
        return result
