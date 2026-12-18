"""Grid-based path planning.

The planner builds axis-aligned (right-angle) routes between two points.
When both coordinates differ it chooses one of two L-shaped corners and,
if street priority is enabled, prefers the corner that lies on a street
cell. Routes that are directly above, below, left or right of the target
are straight lines (the "special case").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Sequence, Tuple, Union

from grid_map import is_street_point

PairLike = Union[Sequence[int], Tuple[int, int]]


@dataclass(frozen=True)
class Point:
    """An integer coordinate on the map."""

    x: int
    y: int


@dataclass
class Route:
    """An ordered list of waypoints with the total Manhattan length.

    Attributes:
        waypoints: Points the route passes through, start first.
        length: Total length of the route in map units.
    """

    waypoints: List[Point] = field(default_factory=list)
    length: int = 0


def _as_pair(value: PairLike) -> Tuple[int, int]:
    """Convert a Point-like value into an ``(x, y)`` tuple of ints."""
    if isinstance(value, Point):
        return value.x, value.y
    x, y = value
    return int(x), int(y)


class PathPlanner:
    """Computes right-angle routes on the grid, preferring streets."""

    def __init__(self, allow_street_priority: bool = True) -> None:
        """Create a planner.

        Args:
            allow_street_priority: When ``True`` the planner prefers L-shaped
                corners that lie on street cells.
        """
        self.allow_street_priority = allow_street_priority

    def plan(self, start: PairLike, goal: PairLike) -> Route:
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Starting ``(x, y)`` coordinate.
            goal: Destination ``(x, y)`` coordinate.

        Returns:
            A :class:`Route` whose waypoints are connected by axis-aligned
            segments. Routes always contain at least two waypoints.
        """
        sx, sy = _as_pair(start)
        gx, gy = _as_pair(goal)
        corners: List[Tuple[int, int]] = []
        if sx != gx and sy != gy:
            horizontal = (gx, sy)
            vertical = (sx, gy)
            corner = horizontal
            if (self.allow_street_priority
                    and self._street_score(vertical) > self._street_score(horizontal)):
                corner = vertical
            corners.append(corner)
        points = [(sx, sy)] + corners + [(gx, gy)]
        waypoints = [Point(x, y) for x, y in points]
        length = sum(self.manhattan(a, b) for a, b in zip(waypoints, waypoints[1:]))
        return Route(waypoints=waypoints, length=length)

    @staticmethod
    def _street_score(point: Tuple[int, int]) -> int:
        """Return 1 if the point lies on a street, otherwise 0."""
        return 1 if is_street_point(point[0], point[1]) else 0

    @staticmethod
    def is_aligned(start: PairLike, goal: PairLike) -> bool:
        """Return ``True`` when start and goal share an x or y coordinate.

        This covers the special case where the rider is directly above,
        below, or beside the target and can move in a straight line.
        """
        sx, sy = _as_pair(start)
        gx, gy = _as_pair(goal)
        return sx == gx or sy == gy

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a.x - b.x) + abs(a.y - b.y)
