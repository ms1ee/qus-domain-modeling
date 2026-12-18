"""Grid-based path planning for riders.

Riders move in straight lines toward their target, at most ``speed`` units
per tick (Euclidean distance). A rider directly above or below its target
(same x coordinate) moves purely vertically (special case), and a rider on
the same row moves purely horizontally. Route planning for display follows
the street grid: a rider first reaches a street line, then travels
horizontally and vertically to the target. Riders advance independently, so
no shared cell is ever blocked, which avoids deadlocks.
"""

import logging
import math
from typing import List, Optional, Sequence, Tuple

from grid_map import DEFAULT_GRID, GridMap

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


def route_length(points: Sequence[Point]) -> int:
    """Return the total Manhattan length of a polyline route."""
    total = 0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        total += abs(x2 - x1) + abs(y2 - y1)
    return total


class PathPlanner:
    """Plans and steps rider movement over the street grid.

    Attributes:
        grid: The GridMap the planner navigates on.
        grid_size: Number of cells per row/column.
        cell_size: Size of one cell in units.
    """

    def __init__(self, grid: Optional[GridMap] = None) -> None:
        """Create a planner for the given grid (default 800x800 map)."""
        self.grid = grid if grid is not None else DEFAULT_GRID
        self.grid_size = self.grid.columns
        self.cell_size = self.grid.cell_size

    @staticmethod
    def _sign(value: int) -> int:
        """Return -1, 0 or 1 according to the sign of ``value``."""
        return (value > 0) - (value < 0)

    def on_street_row(self, y: int) -> bool:
        """Return True if the y coordinate lies on a horizontal street."""
        return y % self.cell_size == 0

    def is_special_case(self, x: int, y: int, tx: int, ty: int) -> bool:
        """Return True when the rider is directly above or below the target.

        In this case the rider moves only along the vertical line x == tx.
        """
        return x == tx and y != ty

    def next_position(self, x: int, y: int, tx: int, ty: int,
                      speed: int) -> Point:
        """Advance from (x, y) toward (tx, ty) by at most ``speed`` units.

        Movement is a straight line toward the target. If the target is
        within ``speed`` units, the rider lands exactly on it.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered this tick.

        Returns:
            The new ``(x, y)`` position.
        """
        budget = max(0, int(speed))
        if budget == 0 or (x == tx and y == ty):
            return x, y

        if x == tx:
            return x, y + self._sign(ty - y) * min(budget, abs(ty - y))
        if y == ty:
            return x + self._sign(tx - x) * min(budget, abs(tx - x)), y

        dx = tx - x
        dy = ty - y
        dist = math.hypot(dx, dy)
        if dist <= budget:
            return tx, ty
        nx = x + int(round(dx * budget / dist))
        ny = y + int(round(dy * budget / dist))
        if nx == x and ny == y:
            if abs(dx) >= abs(dy):
                nx += self._sign(dx)
            else:
                ny += self._sign(dy)
        return nx, ny

    def plan_route(self, start: Point, target: Point) -> List[Point]:
        """Return the corner points of a street-following route.

        Used for display only. The route reaches a street line first (if the
        start is off-street and not in the target column), then runs
        horizontally to the target column, and finally vertically to the
        target.

        Args:
            start: Starting ``(x, y)``.
            target: Destination ``(x, y)``.

        Returns:
            A list of waypoints beginning at ``start`` and ending at
            ``target``, with consecutive duplicates removed.
        """
        x, y = start
        tx, ty = target
        points: List[Point] = [(x, y)]

        def add(point: Point) -> None:
            if points[-1] != point:
                points.append(point)

        if x != tx and not self.on_street_row(y):
            y = self.grid.nearest_street(y)
            add((x, y))
        if x != tx:
            x = tx
            add((x, y))
        if y != ty:
            y = ty
            add((x, y))
        add((tx, ty))
        return points
