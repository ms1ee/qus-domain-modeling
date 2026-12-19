"""Grid-based path planning for the food delivery dispatch simulator.

The city is an 800x800 unit map divided into 8x8 cells of 100x100 units.
Streets run along grid lines, i.e. points whose x or y coordinate is a
multiple of the cell size. Riders move along these streets, making
right-angle turns where needed.
"""

from __future__ import annotations

import logging
from typing import Iterable, List, Tuple

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSIONS = 8

Point = Tuple[int, int]


def _dedupe(points: Iterable[Point]) -> List[Point]:
    """Return integer points with consecutive duplicates removed."""
    result: List[Point] = []
    for point in points:
        current = (int(point[0]), int(point[1]))
        if not result or result[-1] != current:
            result.append(current)
    return result


def _manhattan_path_length(points: List[Point]) -> int:
    """Return the total Manhattan length of a polyline."""
    total = 0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        total += abs(x2 - x1) + abs(y2 - y1)
    return total


class Route:
    """A street-following route described by its corner points.

    Attributes:
        points: Ordered list of (x, y) corner points, starting at the origin.
        length: Total Manhattan length of the route in map units.
    """

    def __init__(self, points: Iterable[Point] = ()) -> None:
        """Create a route from an iterable of points.

        Args:
            points: Corner points of the route in travel order.
        """
        self.points: List[Point] = _dedupe(points)
        self.length: int = _manhattan_path_length(self.points)

    def __repr__(self) -> str:
        return f"Route(points={self.points}, length={self.length})"


class PathPlanner:
    """Computes street-following routes and performs per-tick movement.

    Movement rules:
        * A position on a horizontal street (y is a multiple of the cell
          size) may move along x.
        * A position on a vertical street (x is a multiple of the cell size)
          may move along y.
        * Off-street positions are snapped to the nearest horizontal street
          before any other movement (special case handling).
        * When the rider is directly above or below the target, movement is
          purely vertical and the special case flag is raised.
    """

    def __init__(self, grid_size: int = GRID_DIMENSIONS,
                 cell_size: int = CELL_SIZE) -> None:
        """Create a planner for a grid of ``grid_size`` x ``grid_size`` cells.

        Args:
            grid_size: Number of cells along each axis.
            cell_size: Edge length of one cell in map units.

        Raises:
            ValueError: If either parameter is not positive.
        """
        if grid_size <= 0 or cell_size <= 0:
            raise ValueError("grid_size and cell_size must be positive")
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.max_coord = grid_size * cell_size

    def is_on_horizontal_street(self, y: int) -> bool:
        """Return True if ``y`` lies on a horizontal street line."""
        return y % self.cell_size == 0

    def is_on_vertical_street(self, x: int) -> bool:
        """Return True if ``x`` lies on a vertical street line."""
        return x % self.cell_size == 0

    def is_on_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on at least one street line."""
        return self.is_on_horizontal_street(y) or self.is_on_vertical_street(x)

    def snap_to_street(self, value: int) -> int:
        """Return the nearest grid line coordinate to ``value``.

        The result is clamped to the map boundaries.
        """
        half = self.cell_size // 2
        snapped = ((int(value) + half) // self.cell_size) * self.cell_size
        return max(0, min(snapped, self.max_coord))

    def plan(self, start: Point, goal: Point) -> Route:
        """Compute a street-following route from ``start`` to ``goal``.

        The route prefers horizontal movement first when the start lies on a
        horizontal street, otherwise vertical movement first.

        Args:
            start: Starting (x, y) point.
            goal: Destination (x, y) point.

        Returns:
            A Route whose points are the corner points of the path.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        points: List[Point] = [(sx, sy)]
        cx, cy = sx, sy
        if not self.is_on_street(cx, cy):
            cy = self.snap_to_street(cy)
            points.append((cx, cy))
        if self.is_on_horizontal_street(cy):
            corner = (gx, cy)
        else:
            corner = (cx, gy)
        points.append(corner)
        points.append((gx, gy))
        return Route(points)

    def advance(self, x: int, y: int, tx: int, ty: int,
                distance: int) -> Tuple[int, int, int, bool]:
        """Move from (x, y) toward (tx, ty) along streets by up to ``distance``.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            distance: Maximum travel distance this tick.

        Returns:
            A tuple ``(new_x, new_y, used_distance, special_case)`` where
            ``special_case`` is True if a snap or a direct vertical approach
            to the target happened.
        """
        cs = self.cell_size
        budget = int(distance)
        remaining = budget
        special = False
        while remaining > 0 and (x, y) != (tx, ty):
            if x != tx and y % cs == 0:
                step = min(remaining, abs(tx - x))
                x += step if tx > x else -step
            elif y != ty and x % cs == 0:
                if x == tx:
                    special = True
                step = min(remaining, abs(ty - y))
                y += step if ty > y else -step
            else:
                # Off-street position: snap onto the nearest horizontal street.
                special = True
                snapped = self.snap_to_street(y)
                step = min(remaining, abs(snapped - y))
                y += step if snapped > y else -step
            remaining -= step
        return x, y, budget - remaining, special


DEFAULT_PLANNER = PathPlanner()
