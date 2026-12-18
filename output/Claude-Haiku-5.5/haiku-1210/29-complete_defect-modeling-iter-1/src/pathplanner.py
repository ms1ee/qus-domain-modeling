"""Grid-based path planning along the 8x8 street network.

Routes travel along streets only, using straight segments and right-angle
turns. The planner prefers horizontal-first L-shaped routes and switches to a
vertical-first route when the preferred corner is occupied by another rider,
which helps avoid path conflicts.
"""

import logging
import math
from typing import Iterable, List, Optional, Sequence, Set, Tuple

import globalvar
from grid_map import GridMap, is_street_point, validate_coordinate

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


def _path_length(start: Point, waypoints: Sequence[Point]) -> int:
    """Return the Manhattan length of the path start -> waypoints."""
    total = 0
    current = start
    for point in waypoints:
        total += abs(point[0] - current[0]) + abs(point[1] - current[1])
        current = point
    return total


class Route:
    """A planned route.

    Attributes:
        start: Starting point of the route.
        waypoints: Ordered list of points to visit (start excluded).
        total_distance: Total Manhattan length of the route in map units.
        estimated_ticks: Ticks required at the configured speed.
    """

    def __init__(self, start: Point, waypoints: Sequence[Point],
                 speed: int) -> None:
        """Create a route.

        Args:
            start: Starting point.
            waypoints: Ordered destinations after the start.
            speed: Movement speed in units per tick.
        """
        self.start = start
        self.waypoints: List[Point] = list(waypoints)
        self.total_distance = float(_path_length(start, self.waypoints))
        self.estimated_ticks = (math.ceil(self.total_distance / speed)
                                if speed > 0 else 0)


class PathPlanner:
    """Computes street-following routes on the grid.

    Attributes:
        grid_map: The grid the planner operates on.
        grid_size: Number of cells per side.
        cell_size: Edge length of one cell in map units.
    """

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create a planner.

        Args:
            grid_map: Optional grid; a default 8x8 grid is created otherwise.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()
        self.grid_size = self.grid_map.width
        self.cell_size = self.grid_map.cell_size

    def _check_point(self, point: Iterable[int]) -> Point:
        """Validate a point and make sure it lies on a street."""
        x, y = tuple(point)
        x = validate_coordinate(x, "x")
        y = validate_coordinate(y, "y")
        if not is_street_point(x, y):
            raise ValueError(f"point ({x},{y}) is not on a street")
        return (x, y)

    def plan(self, start: Iterable[int], end: Iterable[int],
             occupied: Optional[Set[Point]] = None,
             speed: Optional[int] = None) -> Route:
        """Plan a street-following route from ``start`` to ``end``.

        Straight routes are used when start and end share a row or column.
        Otherwise an L-shaped route with one right-angle turn is produced.
        When the horizontal-first corner is occupied by another rider the
        vertical-first corner is used instead.

        Args:
            start: Start point (x, y).
            end: Destination point (x, y).
            occupied: Positions currently occupied by other riders.
            speed: Movement speed used for the tick estimate.

        Returns:
            The planned :class:`Route`.
        """
        start_pt = self._check_point(start)
        end_pt = self._check_point(end)
        speed = speed or globalvar.config_value("rider_speed")

        if start_pt == end_pt:
            waypoints: List[Point] = []
        elif start_pt[0] == end_pt[0] or start_pt[1] == end_pt[1]:
            waypoints = [end_pt]
        else:
            horizontal = [(end_pt[0], start_pt[1]), end_pt]
            vertical = [(start_pt[0], end_pt[1]), end_pt]
            blocked = set(occupied or ())
            if horizontal[0] in blocked and vertical[0] not in blocked:
                waypoints = vertical
                logger.debug("route %s->%s: using vertical-first to avoid "
                             "occupied corner", start_pt, end_pt)
            else:
                waypoints = horizontal
        return Route(start_pt, waypoints, speed)

    def plan_sequence(self, start: Iterable[int], stops: Iterable[Iterable[int]],
                      occupied: Optional[Set[Point]] = None,
                      speed: Optional[int] = None) -> Route:
        """Plan a continuous route through several stops in order.

        This implements multi-destination path optimisation for the
        restaurant-to-customer path, chaining legs without backtracking.

        Args:
            start: Start point.
            stops: Ordered destinations.
            occupied: Positions occupied by other riders.
            speed: Movement speed used for the tick estimate.

        Returns:
            A combined :class:`Route`.
        """
        speed = speed or globalvar.config_value("rider_speed")
        start_pt = self._check_point(start)
        waypoints: List[Point] = []
        current = start_pt
        for stop in stops:
            leg = self.plan(current, stop, occupied=occupied, speed=speed)
            waypoints.extend(leg.waypoints)
            current = leg.waypoints[-1] if leg.waypoints else current
        return Route(start_pt, waypoints, speed)
