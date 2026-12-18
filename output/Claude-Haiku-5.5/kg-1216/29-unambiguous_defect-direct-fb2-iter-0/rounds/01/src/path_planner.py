"""Grid-based path planning for the 8x8 delivery map.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Restaurants and customers are placed at cell centres (50, 150, ...,
750). Streets connect the centres, so every route is a sequence of
axis-aligned segments that turn at right angles.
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

    @classmethod
    def plan(cls, start, goal, avoid=None):
        """Plan a right-angle street route from ``start`` to ``goal``.

        Two candidate routes exist (horizontal-first and vertical-first). The
        one whose corner points collide least with ``avoid`` (positions of
        other riders) is chosen, which reduces path conflicts. Because the
        candidate set is fixed and the rider state machine never blocks,
        the planner cannot create a deadlock.

        Args:
            start: Starting point (x, y).
            goal: Destination point (x, y).
            avoid: Optional iterable of points to avoid as corners.

        Returns:
            list[tuple[int, int]]: Waypoints after ``start`` ending at
            ``goal``. Empty if ``start`` already equals ``goal``.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        occupied = {(int(p[0]), int(p[1])) for p in (avoid or ())}
        candidates = [
            cls._corner_route(start, goal, True),
            cls._corner_route(start, goal, False),
        ]
        best = min(
            candidates,
            key=lambda route: sum(1 for p in route[:-1] if p in occupied),
        )
        logger.debug("Planned route %s -> %s: %s", start, goal, best)
        return best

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

    @staticmethod
    def _corner_route(start, goal, x_first):
        """Build a single L-shaped route.

        Args:
            start: Starting point (x, y), different from ``goal``.
            goal: Destination point (x, y).
            x_first: If True travel horizontally first, otherwise vertically.

        Returns:
            list[tuple[int, int]]: Corner (if any) followed by the goal.
        """
        sx, sy = start
        gx, gy = goal
        corner = (gx, sy) if x_first else (sx, gy)
        points = []
        if corner not in (start, goal):
            points.append(corner)
        points.append(goal)
        return points
