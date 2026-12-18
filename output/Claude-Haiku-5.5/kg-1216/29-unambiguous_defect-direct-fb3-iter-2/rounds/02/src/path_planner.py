"""Grid-based path planning along the 8x8 street network.

Streets are the grid lines where x or y is a multiple of CELL_SIZE.
Restaurants and customers sit on street intersections (points where both
coordinates are integer hundreds). Riders are initialised on interior road
points that are not restaurant locations. Movement is always Manhattan
(horizontal or vertical) and prefers staying on streets.
"""

import config


class PathPlanner:
    """Plans and steps movement along the street grid."""

    @staticmethod
    def is_road(x, y):
        """Return True if the point lies on a street inside the map.

        Args:
            x: X coordinate (integer, 0..MAP_SIZE).
            y: Y coordinate (integer, 0..MAP_SIZE).

        Returns:
            True when the point is on a street, otherwise False.
        """
        if not (0 <= x <= config.MAP_SIZE and 0 <= y <= config.MAP_SIZE):
            return False
        return x % config.CELL_SIZE == 0 or y % config.CELL_SIZE == 0

    @staticmethod
    def intersections():
        """Return all street intersections (points at integer hundreds).

        Returns:
            List of (x, y) tuples, 81 points for an 8x8 grid.
        """
        step = config.CELL_SIZE
        count = config.GRID_SIZE + 1
        return [(gx * step, gy * step) for gx in range(count)
                for gy in range(count)]

    @staticmethod
    def road_points():
        """Return interior road points that are not restaurant locations.

        Mid-block points on the vertical streets (x multiple of 100, y offset
        by half a cell) and on the horizontal streets (y multiple of 100,
        x offset by half a cell). Edge streets at 0 and 800 are excluded so
        that riders start strictly inside the map.

        Returns:
            List of (x, y) tuples, all strictly inside (0, MAP_SIZE).
        """
        step = config.CELL_SIZE
        half = step // 2
        count = config.GRID_SIZE + 1
        points = []
        # Vertical streets at interior x positions (100..700).
        for gx in range(1, config.GRID_SIZE):
            for gy in range(config.GRID_SIZE):
                points.append((gx * step, gy * step + half))
        # Horizontal streets at interior y positions (100..700).
        for gx in range(config.GRID_SIZE):
            for gy in range(1, config.GRID_SIZE):
                points.append((gx * step + half, gy * step))
        return points

    @classmethod
    def spawn_point(cls, rider_id):
        """Return a deterministic starting point on a road for a rider.

        The starting point is an interior mid-block road point, never a
        restaurant location. A multiplier coprime with the number of road
        points spreads riders across the map.

        Args:
            rider_id: Unique rider identifier.

        Returns:
            (x, y) tuple of a road point.
        """
        points = cls.road_points()
        return points[(rider_id * 37) % len(points)]

    @staticmethod
    def manhattan_distance(a, b):
        """Return the Manhattan distance between two points.

        Args:
            a: (x, y) tuple.
            b: (x, y) tuple.

        Returns:
            Integer Manhattan distance.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def _sign(value):
        """Return -1, 0 or 1 according to the sign of ``value``."""
        return (value > 0) - (value < 0)

    @classmethod
    def next_step(cls, x, y, tx, ty):
        """Return the next single-unit position on the way to a target.

        Rules (street-first):
            * On a horizontal street (y on grid line) move along x.
            * Otherwise, on a vertical street (x on grid line) move along y.
            * Turns therefore happen only at intersections.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.

        Returns:
            (nx, ny) tuple of the next position.
        """
        if x == tx and y == ty:
            return x, y
        cell = config.CELL_SIZE
        if y % cell == 0 and x != tx:
            return x + cls._sign(tx - x), y
        if x % cell == 0 and y != ty:
            return x, y + cls._sign(ty - y)
        # Fallback for off-street positions (should not occur in normal play).
        if x != tx:
            return x + cls._sign(tx - x), y
        return x, y + cls._sign(ty - y)

    @classmethod
    def plan_route(cls, start, goal):
        """Compute the full unit-step route from ``start`` to ``goal``.

        Args:
            start: (x, y) starting point.
            goal: (x, y) destination point.

        Returns:
            List of (x, y) points including both endpoints.
        """
        path = [tuple(start)]
        current = tuple(start)
        goal = tuple(goal)
        max_steps = 4 * config.MAP_SIZE * 2
        steps = 0
        while current != goal and steps < max_steps:
            current = cls.next_step(current[0], current[1], goal[0], goal[1])
            path.append(current)
            steps += 1
        return path
