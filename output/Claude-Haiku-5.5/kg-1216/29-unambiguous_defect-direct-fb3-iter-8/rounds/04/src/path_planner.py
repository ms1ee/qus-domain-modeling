"""Grid-based path planning for the 800x800 map.

Coordinates that are integer hundreds (both x and y multiples of 100) are
restaurant/customer locations (grid intersections). Every other point is a
road position. Movement is always axis-aligned: riders travel along the
streets, preferring the axis that keeps them on a grid line.
"""

import random

import config


class PathPlanner:
    """Stateless helper providing pathfinding and coordinate utilities."""

    @staticmethod
    def snap_coordinate(value):
        """Clamp a coordinate to the map and snap it to the nearest street line.

        Args:
            value: Raw integer coordinate.

        Returns:
            An integer that is a multiple of ``CELL_SIZE`` within [0, MAP_SIZE].
        """
        size = config.MAP_SIZE
        cell = config.CELL_SIZE
        clamped = min(max(int(value), 0), size)
        snapped = ((clamped + cell // 2) // cell) * cell
        return min(snapped, size)

    @classmethod
    def snap_point(cls, x, y):
        """Snap an (x, y) pair to the nearest grid intersection.

        Args:
            x: Raw x coordinate.
            y: Raw y coordinate.

        Returns:
            Tuple ``(x, y)`` of grid-aligned integer coordinates.
        """
        return cls.snap_coordinate(x), cls.snap_coordinate(y)

    @staticmethod
    def in_bounds(x, y):
        """Return True if (x, y) lies within the map square."""
        size = config.MAP_SIZE
        return 0 <= x <= size and 0 <= y <= size

    @staticmethod
    def is_intersection(x, y):
        """Return True if (x, y) is a restaurant/customer location (integer hundreds)."""
        cell = config.CELL_SIZE
        return PathPlanner.in_bounds(x, y) and x % cell == 0 and y % cell == 0

    @staticmethod
    def is_road(x, y):
        """Return True if (x, y) lies on a street (grid line) within the map."""
        cell = config.CELL_SIZE
        return PathPlanner.in_bounds(x, y) and (x % cell == 0 or y % cell == 0)

    @staticmethod
    def is_roadway(x, y):
        """Return True if (x, y) is a valid road position for a rider.

        Per the PRD, integer-hundred points are restaurant/customer locations,
        so every other in-bounds point counts as a road.
        """
        return PathPlanner.in_bounds(x, y) and not PathPlanner.is_intersection(x, y)

    @staticmethod
    def grid_cell(x, y):
        """Return the 0-based ``(column, row)`` cell index containing a point.

        Row 0 is the bottom row of the map (y close to 0).
        """
        cell = config.CELL_SIZE
        last = config.GRID_CELLS - 1
        col = min(int(x) // cell, last)
        row = min(int(y) // cell, last)
        return col, row

    @staticmethod
    def grid_center(grid_x, grid_y):
        """Return the centre point of the cell that contains ``grid_x, grid_y``.

        Implements ``center_x = (grid_x // 100) * 100 + 50``; coordinates at
        the far map edge are clamped to the last cell.
        """
        size = config.MAP_SIZE
        gx = min(int(grid_x), size - 1)
        gy = min(int(grid_y), size - 1)
        return (gx // 100) * 100 + 50, (gy // 100) * 100 + 50

    @classmethod
    def random_road_point(cls, rng=None):
        """Pick a random point lying on a street.

        Args:
            rng: Optional random generator object exposing ``choice``,
                ``randint`` and ``random``. Defaults to the ``random`` module.

        Returns:
            Tuple ``(x, y)`` of integers on a street.
        """
        rng = rng or random
        size = config.MAP_SIZE
        cell = config.CELL_SIZE
        node = rng.choice(list(range(0, size + 1, cell)))
        along = rng.randint(0, size)
        if rng.random() < 0.5:
            return along, node  # horizontal street at y == node
        return node, along      # vertical street at x == node

    @classmethod
    def plan(cls, start, goal):
        """Compute an axis-aligned route between two points.

        The route is a list of waypoints whose consecutive segments are all
        axis-aligned. Riders directly above or below the goal get a single
        straight segment. Otherwise a single right angle is used; the corner is
        chosen so that a rider already on a vertical grid line keeps moving
        vertically first, and any other rider moves horizontally first.

        Args:
            start: ``(x, y)`` current position, must be within the map.
            goal: ``(x, y)`` target intersection (restaurant/customer location).

        Returns:
            List of ``(x, y)`` waypoints beginning with ``start``.

        Raises:
            ValueError: If start is outside the map or goal is not an intersection.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        if not cls.in_bounds(sx, sy):
            raise ValueError(f"start ({sx}, {sy}) is outside the map")
        if not cls.is_intersection(gx, gy):
            raise ValueError(f"goal ({gx}, {gy}) is not an intersection")

        if (sx, sy) == (gx, gy):
            return [(sx, sy)]
        # Directly above/below or left/right: straight along one line.
        if sx == gx or sy == gy:
            return [(sx, sy), (gx, gy)]
        # Prefer the street the rider is already on.
        if sx % config.CELL_SIZE == 0:
            corner = (sx, gy)   # travel vertically first
        else:
            corner = (gx, sy)   # travel horizontally first
        return [(sx, sy), corner, (gx, gy)]

    @classmethod
    def plan_route(cls, start, stops):
        """Chain several destinations into one continuous waypoint list.

        Args:
            start: Starting ``(x, y)`` position.
            stops: Ordered iterable of intersection points to visit.

        Returns:
            Combined list of waypoints with consecutive duplicates removed.
        """
        path = [(int(start[0]), int(start[1]))]
        current = path[0]
        for stop in stops:
            leg = cls.plan(current, stop)
            for point in leg[1:]:
                if point != path[-1]:
                    path.append(point)
            current = (int(stop[0]), int(stop[1]))
        return path

    @staticmethod
    def route_length(points):
        """Return the total Manhattan length of a waypoint list."""
        total = 0
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            total += abs(bx - ax) + abs(by - ay)
        return total

    @staticmethod
    def sample_points(points, step=50):
        """Sample points every ``step`` units along an axis-aligned polyline.

        Args:
            points: Waypoint list.
            step: Sampling interval in map units.

        Returns:
            List of sampled ``(x, y)`` tuples including the final waypoint.
        """
        if not points:
            return []
        sampled = []
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            dist = abs(bx - ax) + abs(by - ay)
            dir_x = (bx > ax) - (bx < ax)
            dir_y = (by > ay) - (by < ay)
            offset = 0
            while offset < dist:
                if ax != bx:
                    sampled.append((ax + dir_x * offset, ay))
                else:
                    sampled.append((ax, ay + dir_y * offset))
                offset += step
        sampled.append(points[-1])
        return sampled
