"""Grid-based path planning that prefers street (grid-line) movement."""

import math
from dataclasses import dataclass, field
from typing import List, Tuple

Point = Tuple[int, int]

STREET_STEP = 100


@dataclass
class PathSegment:
    """A straight, axis-aligned leg of a route."""

    start_x: int
    start_y: int
    end_x: int
    end_y: int
    direction: str


@dataclass
class Route:
    """A planned route composed of right-angle segments.

    Attributes:
        points: Ordered corner points including start and goal.
        segments: Straight segments between consecutive points.
        total_distance: Sum of segment lengths (Manhattan distance).
    """

    points: List[Point] = field(default_factory=list)
    segments: List[PathSegment] = field(default_factory=list)
    total_distance: int = 0

    def estimated_ticks(self, speed: int) -> int:
        """Return the number of ticks needed to cover the route at ``speed``.

        Args:
            speed: Units per tick. Must be positive.

        Returns:
            Ceiling of ``total_distance / speed``.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        if self.total_distance == 0:
            return 0
        return math.ceil(self.total_distance / speed)


class PathPlanner:
    """Plans right-angle routes on the 800x800 street grid.

    Streets are the lines where x or y is a multiple of 100. Horizontal legs
    are valid only on streets (y multiple of 100) and vertical legs only on
    streets (x multiple of 100). When prioritising streets, the planner picks
    the corner whose legs both lie on streets.
    """

    def __init__(self, prioritize_streets: bool = True) -> None:
        """Create a planner.

        Args:
            prioritize_streets: When True, choose corners that keep the route
                on streets. When False, always travel horizontally first.
        """
        self.prioritize_streets = prioritize_streets

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street grid line."""
        return x % STREET_STEP == 0 or y % STREET_STEP == 0

    @staticmethod
    def _direction(a: Point, b: Point) -> str:
        """Return a compass direction string for the leg ``a -> b``."""
        if a[0] == b[0]:
            return "north" if b[1] > a[1] else "south"
        return "east" if b[0] > a[0] else "west"

    def plan(self, start: Point, goal: Point) -> Route:
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Starting grid point.
            goal: Destination grid point.

        Returns:
            A ``Route`` describing corner points, segments and total distance.
        """
        sx, sy = start
        gx, gy = goal
        if start == goal:
            points: List[Point] = [start]
        elif sx == gx or sy == gy:
            points = [start, goal]
        else:
            horizontal_corner = (gx, sy)
            vertical_corner = (sx, gy)
            horizontal_ok = sy % STREET_STEP == 0
            vertical_ok = sx % STREET_STEP == 0
            if self.prioritize_streets and not horizontal_ok and vertical_ok:
                corner = vertical_corner
            else:
                corner = horizontal_corner
            points = [start, corner, goal]

        segments: List[PathSegment] = []
        total = 0
        for a, b in zip(points, points[1:]):
            length = abs(a[0] - b[0]) + abs(a[1] - b[1])
            total += length
            segments.append(
                PathSegment(a[0], a[1], b[0], b[1], self._direction(a, b))
            )
        return Route(points=points, segments=segments, total_distance=total)
