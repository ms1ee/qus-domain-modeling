"""Grid-based path planning for the 8x8 delivery map.

The map is 800x800 units and is divided into 8x8 cells of 100x100 units.
Streets lie on the grid lines (coordinates that are multiples of 100).
Cell centers (coordinates of the form 100k + 50) are the pickup and delivery
points. Routes are Manhattan paths made of straight, axis-aligned segments
with right-angle turns. When street priority is enabled, the planner prefers
the L-shaped route whose segments run along streets.
"""

import logging
import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
DEFAULT_SPEED = 50

Point = Tuple[int, int]


def validate_coordinate(value: object, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: The value to check.
        name: Label used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or lies outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} must be between 0 and {MAP_SIZE} (got {value})")
    return value


def grid_cell_of(x: int, y: int) -> Point:
    """Return the (column, row) grid cell containing the point ``(x, y)``.

    Points on the outer boundary (800) are clamped into the last cell.
    """
    col = min(x // CELL_SIZE, GRID_SIZE - 1)
    row = min(y // CELL_SIZE, GRID_SIZE - 1)
    return col, row


def to_grid_center(x: int, y: int) -> Point:
    """Convert raw coordinates into the center point of their grid cell.

    Uses ``center_x = (grid_x // 100) * 100 + 50`` for both axes.

    Args:
        x: Raw x coordinate (0-800).
        y: Raw y coordinate (0-800).

    Returns:
        The ``(center_x, center_y)`` tuple of the containing cell.
    """
    col, row = grid_cell_of(x, y)
    return col * CELL_SIZE + CELL_SIZE // 2, row * CELL_SIZE + CELL_SIZE // 2


def segment_on_street(a: Point, b: Point) -> bool:
    """Return True if the axis-aligned segment ``a``-``b`` lies on a street."""
    if a[1] == b[1]:
        return a[1] % CELL_SIZE == 0
    if a[0] == b[0]:
        return a[0] % CELL_SIZE == 0
    return False


@dataclass
class Grid:
    """Description of the 8x8 grid used for pathfinding and display."""

    width: int = GRID_SIZE
    height: int = GRID_SIZE
    cell_size: int = CELL_SIZE

    def contains(self, x: int, y: int) -> bool:
        """Return True if the point lies inside the map bounds."""
        return 0 <= x <= self.width * self.cell_size and 0 <= y <= self.height * self.cell_size


@dataclass
class Route:
    """A planned path from a start point through zero or more waypoints.

    Attributes:
        start: Starting point of the route.
        waypoints: Ordered list of corner/target points (excluding start).
        total_distance: Total Manhattan length of the route in map units.
        estimated_time: Ticks needed at the planned speed.
        special_case: True when the target is directly above/below/beside
            the start (straight-line movement).
    """

    start: Point
    waypoints: List[Point] = field(default_factory=list)
    total_distance: int = 0
    estimated_time: int = 0
    special_case: bool = False

    def points(self) -> List[Point]:
        """Return the start point followed by all waypoints."""
        return [self.start] + list(self.waypoints)


class PathPlanner:
    """Computes street-following Manhattan routes on the grid."""

    def __init__(self, allow_street_priority: bool = True, grid: Grid = None) -> None:
        """Create a planner.

        Args:
            allow_street_priority: Prefer L-shaped routes running along streets.
            grid: Optional grid description; defaults to the 8x8 map.
        """
        self.allow_street_priority = allow_street_priority
        self.grid = grid or Grid()

    @staticmethod
    def _check_point(point: Sequence[int]) -> Point:
        """Validate a point and return it as an integer tuple."""
        if len(point) != 2:
            raise ValueError("a point must have exactly two coordinates")
        return (
            validate_coordinate(point[0], "x"),
            validate_coordinate(point[1], "y"),
        )

    @staticmethod
    def _path_length(start: Point, waypoints: Sequence[Point]) -> int:
        """Return the Manhattan length of the polyline start -> waypoints."""
        total = 0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total

    @staticmethod
    def _street_score(start: Point, waypoints: Sequence[Point]) -> int:
        """Count how many segments of the polyline run along streets."""
        points = [start] + list(waypoints)
        return sum(
            1 for i in range(len(points) - 1) if segment_on_street(points[i], points[i + 1])
        )

    def plan(self, start: Sequence[int], target: Sequence[int], speed: int = DEFAULT_SPEED) -> Route:
        """Plan a route from ``start`` to ``target``.

        Special cases:
            * Same location: empty route.
            * Target directly above/below or beside the start: a single
              straight segment (``special_case`` is True).
            * Otherwise: an L-shaped route. With street priority enabled the
              L-shape with more street-aligned segments is chosen; ties prefer
              horizontal-first movement.

        Args:
            start: Current ``(x, y)`` position.
            target: Destination ``(x, y)`` position.
            speed: Movement speed in units per tick (must be positive).

        Returns:
            A :class:`Route` describing the path.

        Raises:
            ValueError: For invalid coordinates or a non-positive speed.
        """
        sx, sy = self._check_point(start)
        tx, ty = self._check_point(target)
        if speed <= 0:
            raise ValueError("speed must be positive")

        origin = (sx, sy)
        destination = (tx, ty)
        if origin == destination:
            return Route(start=origin)

        special = False
        if sx == tx or sy == ty:
            waypoints = [destination]
            special = True
        else:
            horizontal_first = [(tx, sy), destination]
            vertical_first = [(sx, ty), destination]
            if (
                self.allow_street_priority
                and self._street_score(origin, vertical_first)
                > self._street_score(origin, horizontal_first)
            ):
                waypoints = vertical_first
            else:
                waypoints = horizontal_first

        distance = self._path_length(origin, waypoints)
        estimated = math.ceil(distance / speed)
        logger.debug("Planned route %s -> %s: %s (%d units)", origin, destination, waypoints, distance)
        return Route(
            start=origin,
            waypoints=waypoints,
            total_distance=distance,
            estimated_time=estimated,
            special_case=special,
        )

    def plan_sequence(
        self,
        start: Sequence[int],
        stops: Sequence[Sequence[int]],
        speed: int = DEFAULT_SPEED,
    ) -> Route:
        """Plan one continuous route through several stops in order.

        Used for the restaurant -> customer path so that the complete journey
        can be displayed as one connected polyline.

        Args:
            start: Starting ``(x, y)`` position.
            stops: Ordered destinations to visit.
            speed: Movement speed in units per tick.

        Returns:
            A combined :class:`Route`.
        """
        origin = self._check_point(start)
        current = origin
        waypoints: List[Point] = []
        total = 0
        special = False
        for stop in stops:
            leg = self.plan(current, stop, speed)
            waypoints.extend(leg.waypoints)
            total += leg.total_distance
            special = special or leg.special_case
            current = self._check_point(stop)
        estimated = math.ceil(total / speed) if total else 0
        return Route(
            start=origin,
            waypoints=waypoints,
            total_distance=total,
            estimated_time=estimated,
            special_case=special,
        )
