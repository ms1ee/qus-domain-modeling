"""Grid geometry and path planning.

The map is an 800x800 coordinate system divided into an 8x8 grid of 100x100
cells. Grid lines (coordinates that are multiples of 100) are streets.
Riders travel along axis-aligned segments, preferring street lines.
"""

import logging
from dataclasses import dataclass, field
from math import ceil
from typing import Iterable, List, Optional, Tuple

import config

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


def map_size() -> int:
    """Return the map size in units."""
    return config.get("map_size")


def cell_size() -> int:
    """Return the size of one grid cell in units."""
    return config.get("cell_size")


def grid_dim() -> int:
    """Return the number of grid cells along one axis."""
    return config.get("grid_dim")


def validate_coordinate(value: object, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within the map range.

    Used by user-input validation; out-of-range values are rejected.

    Args:
        value: Value to validate.
        name: Human-readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0..map_size.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= map_size():
        raise ValueError(f"{name} {value} is out of range 0-{map_size()}")
    return value


def clamp_coordinate(value: object) -> int:
    """Convert an arbitrary value to an integer coordinate inside the map.

    Handles abnormal input gracefully: numeric strings and floats are
    converted (rounded), non-numeric values fall back to 0, and values
    outside the map are clamped to the boundary.

    Args:
        value: Raw coordinate value.

    Returns:
        An integer in the range 0..map_size.
    """
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError, OverflowError):
        logger.warning("Abnormal coordinate %r replaced with 0", value)
        number = 0
    clamped = min(max(number, 0), map_size())
    if clamped != number:
        logger.warning("Coordinate %s clamped to %s", number, clamped)
    return clamped


def cell_index(value: int) -> int:
    """Return the grid index (0..grid_dim-1) that contains ``value``.

    Values at the far boundary (equal to the map size) map to the last cell.
    """
    index = value // cell_size()
    return min(max(index, 0), grid_dim() - 1)


def to_cell_center(value: int) -> int:
    """Convert a coordinate to the center of its grid cell.

    Implements ``center = (value // 100) * 100 + 50`` with the boundary
    clamped to the last cell.
    """
    return cell_index(value) * cell_size() + cell_size() // 2


def is_on_street(value: int) -> bool:
    """Return True if the coordinate lies on a grid line (a street)."""
    return value % cell_size() == 0


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


@dataclass
class Route:
    """A planned route through the grid.

    Attributes:
        waypoints: Ordered points, starting at the rider position and
            ending at the customer location.
        total_distance: Total travelled distance in units.
        estimated_time: Estimated number of ticks needed to travel the route.
    """

    waypoints: List[Point] = field(default_factory=list)
    total_distance: float = 0.0
    estimated_time: int = 0


class PathPlanner:
    """Grid-based path planner with street preference and conflict avoidance."""

    def __init__(self, avoid_conflicts: bool = True) -> None:
        """Create a planner.

        Args:
            avoid_conflicts: When True, corners occupied by other riders are
                avoided if an alternative corner exists.
        """
        self.avoid_conflicts = avoid_conflicts

    def plan(
        self,
        start: Point,
        target: Point,
        occupied: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Plan an axis-aligned path from ``start`` to ``target``.

        Special cases:
            * Same position: returns an empty list.
            * Directly above/below or left/right of the target: a straight
              segment is returned.
            * Otherwise a single right-angle corner is used. The corner is
              chosen so that the first segment runs along a street when
              possible.

        Args:
            start: Current position.
            target: Destination position (grid cell center).
            occupied: Positions currently held by other riders.

        Returns:
            List of waypoints excluding the start and ending with the target.
        """
        sx, sy = start
        tx, ty = target
        if start == target:
            return []
        if sx == tx or sy == ty:
            return [target]

        corner_h = (tx, sy)  # horizontal first, then vertical
        corner_v = (sx, ty)  # vertical first, then horizontal

        if is_on_street(sx) and not is_on_street(sy):
            candidates = [corner_v, corner_h]
        else:
            candidates = [corner_h, corner_v]

        if self.avoid_conflicts and occupied:
            blocked = set(occupied)
            for corner in candidates:
                if corner not in blocked:
                    return [corner, target]
            logger.debug("All corners occupied between %s and %s", start, target)
        return [candidates[0], target]

    def plan_route(
        self,
        start: Point,
        restaurant: Point,
        customer: Point,
        speed: int,
        occupied: Optional[Iterable[Point]] = None,
    ) -> Route:
        """Plan the full pickup-then-delivery route for one order.

        Args:
            start: Rider position.
            restaurant: Restaurant cell center.
            customer: Customer cell center.
            speed: Rider speed in units per tick (used for time estimate).
            occupied: Positions held by other riders.

        Returns:
            A Route with all waypoints, total distance and estimated ticks.
        """
        occupied_list = list(occupied) if occupied else None
        waypoints: List[Point] = [start]
        waypoints.extend(self.plan(start, restaurant, occupied_list))
        waypoints.extend(self.plan(restaurant, customer, occupied_list))

        distance = 0.0
        for prev, nxt in zip(waypoints, waypoints[1:]):
            distance += manhattan(prev, nxt)
        estimated = int(ceil(distance / speed)) if speed > 0 else 0
        return Route(waypoints=waypoints, total_distance=distance,
                     estimated_time=estimated)
