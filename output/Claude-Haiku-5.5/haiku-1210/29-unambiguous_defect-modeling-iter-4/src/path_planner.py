"""Grid-based path planning for the 8x8 street map.

Streets are the grid lines where x or y is a multiple of the cell size.
Restaurant and customer locations are cell centers (e.g. 50, 150, ...).
Routes are built from axis-aligned segments, preferring a corner that lies
on a street so that the first leg travels along a road.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from config import CONFIG

Point = tuple[int, int]


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point (x, y).
        b: Second point (x, y).

    Returns:
        Sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_road_point(x: int, y: int) -> bool:
    """Return True if the point lies on a street grid line.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True when x or y is a multiple of the cell size.
    """
    cell = CONFIG["cell_size"]
    return x % cell == 0 or y % cell == 0


def snap_to_road(point: Point) -> Point:
    """Move an off-street point horizontally to the nearest vertical street.

    Points already on a street are returned unchanged.

    Args:
        point: Coordinates to snap.

    Returns:
        A point lying on a street.
    """
    if is_road_point(*point):
        return point
    cell = CONFIG["cell_size"]
    x, y = point
    return ((x + cell // 2) // cell * cell, y)


@dataclass
class Route:
    """A planned route as a sequence of waypoints.

    Attributes:
        points: Waypoints, starting with the origin and ending at the goal.
        total_distance: Sum of Manhattan lengths of all segments.
    """

    points: list[Point] = field(default_factory=list)
    total_distance: int = 0

    def estimated_ticks(self, speed: int) -> int:
        """Estimate how many ticks are needed to traverse the route.

        Args:
            speed: Rider speed in units per tick.

        Returns:
            Number of ticks, rounded up.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        if self.total_distance == 0:
            return 0
        return math.ceil(self.total_distance / speed)


class PathPlanner:
    """Computes street-following routes on the grid."""

    def __init__(self, grid_size: int | None = None) -> None:
        """Create a planner.

        Args:
            grid_size: Grid dimension (cells per side); defaults to config.
        """
        self.grid_size = grid_size or CONFIG["grid_dimension"]
        self.map_size = CONFIG["map_size"]

    def in_bounds(self, point: Point) -> bool:
        """Return True if the point lies within the map.

        Args:
            point: Coordinates to check.

        Returns:
            True when 0 <= x, y <= map_size.
        """
        return all(0 <= value <= self.map_size for value in point)

    def plan(self, start: Point, goal: Point) -> Route:
        """Plan a route from start to goal.

        Special cases handled:
            * Start off-street: first snapped to the nearest street.
            * Goal directly above/below/left/right: straight movement.
            * General case: an L-shaped route whose corner lies on a street.

        Args:
            start: Current position.
            goal: Destination position.

        Returns:
            The planned Route.

        Raises:
            ValueError: If either point is outside the map.
        """
        if not self.in_bounds(start) or not self.in_bounds(goal):
            raise ValueError(f"points out of map bounds: {start} -> {goal}")
        points: list[Point] = [start]
        current = start
        if not is_road_point(*current):
            current = snap_to_road(current)
            points.append(current)
        if current != goal:
            if current[0] != goal[0] and current[1] != goal[1]:
                points.append(self._choose_corner(current, goal))
            points.append(goal)
        return self._build_route(points)

    def plan_sequence(self, start: Point, stops: list[Point]) -> Route:
        """Plan a continuous route through several stops in order.

        Used for multi-destination routes (e.g. restaurant then customer).

        Args:
            start: Origin position.
            stops: Ordered list of destinations.

        Returns:
            A Route covering all legs.
        """
        points: list[Point] = [start]
        current = start
        for stop in stops:
            leg = self.plan(current, stop)
            points.extend(leg.points[1:])
            current = stop
        return self._build_route(points)

    @staticmethod
    def _choose_corner(current: Point, goal: Point) -> Point:
        """Choose the L-shaped corner whose first leg follows a street.

        Args:
            current: Current on-street position.
            goal: Destination position.

        Returns:
            The corner point.
        """
        horizontal_first = (goal[0], current[1])
        vertical_first = (current[0], goal[1])
        if current[1] % CONFIG["cell_size"] == 0:
            return horizontal_first
        if current[0] % CONFIG["cell_size"] == 0:
            return vertical_first
        return horizontal_first

    @staticmethod
    def _build_route(points: list[Point]) -> Route:
        """Remove consecutive duplicates and compute the total distance.

        Args:
            points: Raw waypoint list.

        Returns:
            A Route built from the cleaned waypoints.
        """
        cleaned: list[Point] = []
        for point in points:
            if not cleaned or cleaned[-1] != point:
                cleaned.append(point)
        total = sum(manhattan(a, b) for a, b in zip(cleaned, cleaned[1:]))
        return Route(points=cleaned, total_distance=total)
