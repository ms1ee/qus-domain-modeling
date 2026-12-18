"""Grid-based path planning for the 8x8 dispatch map.

The map is 800x800 units split into 100x100 cells. Streets are the grid
lines where ``x % 100 == 0`` or ``y % 100 == 0``. Routes are built from
axis-aligned legs, preferring corners whose legs run along streets and
avoiding corners already occupied by other riders.
"""

import logging
from typing import Iterable, List, Optional, Sequence, Set, Tuple

Point = Tuple[int, int]

GRID_SIZE = 800
CELL_SIZE = 100

logger = logging.getLogger("dispatch.path")


class PathPlanner:
    """Plans axis-aligned routes that favour streets."""

    @staticmethod
    def is_on_street(point: Point) -> bool:
        """Return True if ``point`` lies on a street (grid line).

        Args:
            point: ``(x, y)`` coordinate.

        Returns:
            True when either coordinate is a multiple of the cell size.
        """
        x, y = point
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_straight(start: Point, goal: Point) -> bool:
        """Return True when ``goal`` is directly above/below or beside ``start``.

        This is the "special case" in which the rider moves in a single
        straight line without a corner.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def _leg_on_street(a: Point, b: Point) -> bool:
        """Return True if the axis-aligned leg a->b runs along a street."""
        if a[1] == b[1]:
            return a[1] % CELL_SIZE == 0
        return a[0] % CELL_SIZE == 0

    @classmethod
    def plan_route(
        cls,
        start: Sequence[int],
        goal: Sequence[int],
        occupied: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Compute waypoints from ``start`` to ``goal``.

        Args:
            start: Current ``(x, y)`` position.
            goal: Destination ``(x, y)`` position.
            occupied: Points currently occupied by other riders; corners in
                this set are avoided when an alternative exists.

        Returns:
            List of waypoints excluding ``start``. The last element is
            ``goal`` (unless already there, in which case the list is empty).
        """
        s = (int(start[0]), int(start[1]))
        g = (int(goal[0]), int(goal[1]))
        if s == g:
            return []
        if s[0] == g[0] or s[1] == g[1]:
            return [g]

        blocked = set(occupied or ())
        corners = [(g[0], s[1]), (s[0], g[1])]

        def rank(indexed: Tuple[int, Point]) -> Tuple[bool, int, int]:
            index, corner = indexed
            score = cls._leg_on_street(s, corner) + cls._leg_on_street(corner, g)
            return (corner in blocked, -score, index)

        best = min(enumerate(corners), key=rank)[1]
        logger.debug("Route %s -> %s via corner %s", s, g, best)
        return [best, g]

    @classmethod
    def plan_order_route(
        cls,
        start: Sequence[int],
        restaurant: Sequence[int],
        customer: Sequence[int],
        occupied: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Plan the continuous route start -> restaurant -> customer.

        Returns:
            Waypoints for the pickup leg followed by the delivery leg.
        """
        pickup = cls.plan_route(start, restaurant, occupied)
        delivery = cls.plan_route(restaurant, customer, occupied)
        return pickup + delivery

    @staticmethod
    def route_length(start: Sequence[int], points: Iterable[Point]) -> int:
        """Return the total Manhattan length of the route through ``points``."""
        total = 0
        cur = (int(start[0]), int(start[1]))
        for p in points:
            total += abs(p[0] - cur[0]) + abs(p[1] - cur[1])
            cur = p
        return total
