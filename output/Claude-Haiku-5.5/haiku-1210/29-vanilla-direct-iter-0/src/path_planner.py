"""Grid-based path planning for riders.

The city is an 800x800 unit map divided into 8x8 cells of 100x100 units.
Streets are the grid lines where an x or y coordinate is a multiple of 100.
The planner prefers routes along streets and always produces axis-aligned
segments, so riders move horizontally or vertically only.
"""

import math

MAP_SIZE = 800
CELL_SIZE = 100


class PathPlanner:
    """Compute street-preferring, axis-aligned routes between two points."""

    STREET_COST = 1
    OFF_STREET_COST = 2

    @staticmethod
    def snap_to_street(value):
        """Snap a single coordinate to the nearest street line.

        Args:
            value: Coordinate value between 0 and 800.

        Returns:
            The nearest multiple of 100 within the map bounds.
        """
        base = (value // CELL_SIZE) * CELL_SIZE
        snapped = base if value - base <= CELL_SIZE // 2 else base + CELL_SIZE
        return max(0, min(MAP_SIZE, snapped))

    @staticmethod
    def is_street_point(x, y):
        """Return True when the point lies on a street line.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True if x or y is a multiple of 100.
        """
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @classmethod
    def segment_cost(cls, a, b):
        """Return the cost of an axis-aligned segment.

        Segments that lie along a street are cheaper than off-street ones.

        Args:
            a: Start point ``(x, y)``.
            b: End point ``(x, y)``.

        Returns:
            Numeric cost of the segment.
        """
        ax, ay = a
        bx, by = b
        if ay == by:
            length = abs(bx - ax)
            on_street = ay % CELL_SIZE == 0
        else:
            length = abs(by - ay)
            on_street = ax % CELL_SIZE == 0
        factor = cls.STREET_COST if on_street else cls.OFF_STREET_COST
        return length * factor

    @classmethod
    def path_cost(cls, points):
        """Return the total cost of a polyline.

        Args:
            points: Sequence of points.

        Returns:
            Sum of segment costs.
        """
        return sum(cls.segment_cost(a, b) for a, b in zip(points, points[1:]))

    @staticmethod
    def path_length(points):
        """Return the Manhattan length of a polyline.

        Args:
            points: Sequence of points.

        Returns:
            Total travelled distance in units.
        """
        return sum(
            abs(b[0] - a[0]) + abs(b[1] - a[1])
            for a, b in zip(points, points[1:])
        )

    @classmethod
    def plan(cls, start, goal):
        """Plan a route from ``start`` to ``goal``.

        The route first joins the street network if the start point is not
        on a street, then follows the cheaper of the two L-shaped routes that
        travel mostly along streets.  The returned list includes the start
        point as its first element.

        Args:
            start: Start point ``(x, y)``.
            goal: Goal point ``(x, y)``.

        Returns:
            List of waypoints beginning with ``start`` and ending with ``goal``.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return [start]

        points = [start]
        current = start
        if not cls.is_street_point(*current):
            cx, cy = current
            horizontal = (cls.snap_to_street(cx), cy)
            vertical = (cx, cls.snap_to_street(cy))
            snap = min(
                (horizontal, vertical),
                key=lambda p: abs(p[0] - cx) + abs(p[1] - cy),
            )
            points.append(snap)
            current = snap

        if current == goal:
            return points

        gx, gy = goal
        cx, cy = current
        corner_a = (gx, cy)
        corner_b = (cx, gy)
        corner = min(
            (corner_a, corner_b),
            key=lambda c: (cls.path_cost([current, c, goal]), 0 if c == corner_a else 1),
        )
        for nxt in (corner, goal):
            if nxt != current:
                points.append(nxt)
                current = nxt
        return points

    @classmethod
    def plan_distance(cls, start, goal):
        """Return the planned route length between two points.

        Args:
            start: Start point.
            goal: Goal point.

        Returns:
            Route length in units.
        """
        return cls.path_length(cls.plan(start, goal))

    @staticmethod
    def estimated_ticks(length, speed):
        """Return the number of ticks needed to cover ``length`` units.

        Args:
            length: Distance in units.
            speed: Speed in units per tick.

        Returns:
            Integer number of ticks, rounded up.
        """
        if speed <= 0:
            return 0
        return int(math.ceil(length / speed))
