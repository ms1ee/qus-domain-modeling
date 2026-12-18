"""Grid-based path planning for the 8x8 delivery map.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Streets are grid lines: points where x or y is a multiple of 100.
Restaurants and customers are placed at cell centres (50, 150, ..., 750).
Routes travel along streets and use right-angle turns. Only the final short
access step from the street into a cell centre leaves the street grid.
"""

import logging

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
HALF_CELL = CELL_SIZE // 2


class PathPlanner:
    """Computes street-following routes between points on the map."""

    @staticmethod
    def cell_center(value):
        """Convert a raw coordinate into the centre of its grid cell.

        Implements ``center = (grid // 100) * 100 + 50`` with the cell index
        clamped to the valid range 0..7 so that 800 maps to the last cell.

        Args:
            value: Raw coordinate (0-800).

        Returns:
            int: Centre coordinate of the cell containing ``value``.
        """
        index = int(value) // CELL_SIZE
        index = max(0, min(GRID_SIZE - 1, index))
        return index * CELL_SIZE + HALF_CELL

    @classmethod
    def snap(cls, x, y):
        """Snap a raw (x, y) pair to the centre of its grid cell.

        Args:
            x: Raw x coordinate.
            y: Raw y coordinate.

        Returns:
            tuple[int, int]: Grid cell centre point.
        """
        return cls.cell_center(x), cls.cell_center(y)

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan (street) distance between two points.

        Args:
            a: Point (x, y).
            b: Point (x, y).

        Returns:
            int: Sum of absolute coordinate differences.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_grid_point(point):
        """Check whether a point is a valid grid cell centre.

        Args:
            point: Point (x, y).

        Returns:
            bool: True if both coordinates are cell centres inside the map.
        """
        x, y = point
        return all(
            0 <= v < MAP_SIZE and v % CELL_SIZE == HALF_CELL for v in (x, y)
        )

    @staticmethod
    def is_on_street(point):
        """Return True if the point lies on a street (grid line).

        Args:
            point: Point (x, y).

        Returns:
            bool: True when x or y is a multiple of 100.
        """
        x, y = point
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def _nearest_street_value(value):
        """Return the nearest grid line value (multiple of 100) within 0-800."""
        low = (int(value) // CELL_SIZE) * CELL_SIZE
        high = low + CELL_SIZE
        if high > MAP_SIZE:
            return low
        return low if value - low <= high - value else high

    @classmethod
    def _street_route(cls, a, b, occupied):
        """Route between two street points using only street segments.

        Args:
            a: Starting street point.
            b: Destination street point.
            occupied: Set of points to avoid as corners when possible.

        Returns:
            list[tuple[int, int]]: Waypoints after ``a`` ending at ``b``.
        """
        if a == b:
            return []
        if a[0] == b[0] or a[1] == b[1]:
            return [b]
        corners = [(a[0], b[1]), (b[0], a[1])]
        valid = [c for c in corners if cls.is_on_street(c)] or corners
        corner = min(valid, key=lambda c: c in occupied)
        return [corner, b]

    @classmethod
    def plan(cls, start, goal, avoid=None):
        """Plan a street-first route from ``start`` to ``goal``.

        The route first reaches a street, then follows street segments with
        right-angle turns to a street point next to the goal. If the goal is a
        cell centre, the last step enters the cell from that street point.
        Corner choices avoid positions in ``avoid`` (other riders) when
        possible.

        Args:
            start: Starting point (x, y).
            goal: Destination point (x, y).
            avoid: Optional iterable of points to avoid.

        Returns:
            list[tuple[int, int]]: Waypoints after ``start`` ending at
            ``goal``. Empty if ``start`` already equals ``goal``.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        occupied = {(int(p[0]), int(p[1])) for p in (avoid or ())}

        route = []
        current = start
        if not cls.is_on_street(current):
            corner = (current[0], cls._nearest_street_value(current[1]))
            route.append(corner)
            current = corner

        if cls.is_on_street(goal):
            approaches = [goal]
        else:
            gx, gy = goal
            candidates = [(gx, gy - HALF_CELL), (gx, gy + HALF_CELL),
                          (gx - HALF_CELL, gy), (gx + HALF_CELL, gy)]
            approaches = [p for p in candidates
                          if 0 <= p[0] <= MAP_SIZE and 0 <= p[1] <= MAP_SIZE
                          and cls.is_on_street(p)]
        approach = min(
            approaches,
            key=lambda p: (cls.manhattan(current, p), p in occupied),
        )
        route.extend(cls._street_route(current, approach, occupied))
        if approach != goal:
            route.append(goal)
        logger.debug("Planned route %s -> %s: %s", start, goal, route)
        return route

    @classmethod
    def plan_multi(cls, start, stops, avoid=None):
        """Plan a continuous route through several stops in order.

        Used for the restaurant-then-customer path of an order.

        Args:
            start: Starting point (x, y).
            stops: Ordered list of destination points.
            avoid: Optional iterable of points to avoid.

        Returns:
            list[tuple[int, int]]: Concatenated waypoints (start excluded).
        """
        route = []
        current = start
        for stop in stops:
            route.extend(cls.plan(current, stop, avoid))
            current = stop
        return route

    @staticmethod
    def route_length(points):
        """Return the total street length of a polyline.

        Args:
            points: Ordered list of points, first element is the start.

        Returns:
            int: Sum of Manhattan distances between consecutive points.
        """
        total = 0
        for a, b in zip(points, points[1:]):
            total += PathPlanner.manhattan(a, b)
        return total

    @staticmethod
    def estimate_ticks(distance, speed):
        """Estimate the number of ticks needed to cover ``distance``.

        Args:
            distance: Distance in map units.
            speed: Speed in units per tick (positive integer).

        Returns:
            int: Ceiling of distance / speed.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return -(-distance // speed)
