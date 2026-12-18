"""Grid-based path planning for riders.

Routes prefer streets: a rider that is not on a street first moves to the
nearest street line, then travels horizontally along streets, and finally
moves vertically to the target. Each tick a rider moves at most ``speed``
units along a single axis (street-following, one straight segment per tick).
A rider directly above or below its target (same x coordinate) moves along a
single vertical line (special case). Riders advance independently, so no
shared cell is ever blocked, which avoids deadlocks.
"""

import logging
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

        Only one axis is moved per tick, in this priority:
            1. If not on a street and not in the target column, move
               vertically to the nearest street line.
            2. Move horizontally until the target column is reached.
            3. Move vertically to the target.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered this tick.

        Returns:
            The new ``(x, y)`` position.
        """
        step_budget = max(0, int(speed))
        if step_budget == 0:
            return x, y

        if x != tx and not self.on_street_row(y):
            street_y = self.grid.nearest_street(y)
            step = min(step_budget, abs(street_y - y))
            return x, y + self._sign(street_y - y) * step

        if x != tx:
            step = min(step_budget, abs(tx - x))
            return x + self._sign(tx - x) * step, y

        if y != ty:
            step = min(step_budget, abs(ty - y))
            return x, y + self._sign(ty - y) * step

        return x, y

    def plan_route(self, start: Point, target: Point) -> List[Point]:
        """Return the corner points of a street-following route.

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
