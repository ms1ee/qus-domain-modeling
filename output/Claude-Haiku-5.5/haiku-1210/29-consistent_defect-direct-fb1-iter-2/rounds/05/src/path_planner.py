"""Grid-based path planning for riders on the 800x800 street map.

The map is divided into 8x8 cells of 100x100 units. Streets lie on grid
lines (x or y is a multiple of 100). Restaurant and customer locations are
the intersections (both coordinates are multiples of 100). Riders always
travel along streets and make right-angle turns only at intersections.
"""

import math

GRID_SIZE = 800
CELL_SIZE = 100


class PathPlanner:
    """Stateless helper providing grid-aware path computations."""

    @staticmethod
    def snap(x, y):
        """Convert raw coordinates to the top-left corner of their grid cell.

        Coordinates outside 0-800 are clamped to the map boundary first.

        Args:
            x: Raw x coordinate.
            y: Raw y coordinate.

        Returns:
            Tuple ``(snapped_x, snapped_y)`` of integers.
        """
        sx = min(max(int(x), 0), GRID_SIZE)
        sy = min(max(int(y), 0), GRID_SIZE)
        return ((sx // CELL_SIZE) * CELL_SIZE, (sy // CELL_SIZE) * CELL_SIZE)

    @staticmethod
    def is_on_street(x, y):
        """Return True if the point lies on a street (grid line)."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_intersection(x, y):
        """Return True if the point is a street intersection."""
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def euclidean(a, b):
        """Return the Euclidean distance between two points."""
        return math.hypot(a[0] - b[0], a[1] - b[1])

    @staticmethod
    def _toward(current, goal, speed):
        """Return a signed step of at most ``speed`` moving toward ``goal``."""
        delta = goal - current
        if delta == 0:
            return 0
        step = min(speed, abs(delta))
        return step if delta > 0 else -step

    @classmethod
    def next_step(cls, pos, target, speed):
        """Compute the rider's position after one tick of movement.

        Movement rules:
          * If the rider is off-street (neither coordinate on a grid line),
            it first moves vertically to the nearest street line.
          * If the rider is on a horizontal street and not yet aligned with
            the target's x, it moves horizontally (street priority).
          * Otherwise it moves vertically. This covers both the normal turn
            at an intersection and the special case of a rider directly
            above or below its target.

        Args:
            pos: Current ``(x, y)`` position.
            target: Destination ``(x, y)`` position.
            speed: Maximum distance to travel this tick.

        Returns:
            New ``(x, y)`` position after the step (never overshoots).

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        x, y = pos
        tx, ty = target
        if (x, y) == (tx, ty):
            return (x, y)
        if x % CELL_SIZE != 0 and y % CELL_SIZE != 0:
            nearest_y = int(round(y / CELL_SIZE)) * CELL_SIZE
            return (x, y + cls._toward(y, nearest_y, speed))
        if y % CELL_SIZE == 0 and x != tx:
            return (x + cls._toward(x, tx, speed), y)
        return (x, y + cls._toward(y, ty, speed))

    @classmethod
    def route_points(cls, start, target):
        """Return the street waypoints of a right-angle route.

        The route travels along the street through ``start`` first if it is a
        horizontal street, otherwise along the vertical street, then turns once
        to reach ``target``.

        Args:
            start: Starting ``(x, y)`` position.
            target: Destination ``(x, y)`` position.

        Returns:
            List of ``(x, y)`` waypoints beginning with ``start``.
        """
        sx, sy = start
        tx, ty = target
        points = [(sx, sy)]
        corner = (tx, sy) if sy % CELL_SIZE == 0 else (sx, ty)
        if corner != points[-1]:
            points.append(corner)
        if points[-1] != (tx, ty):
            points.append((tx, ty))
        return points

    @staticmethod
    def path_length(points):
        """Return the total Manhattan length of a polyline of waypoints."""
        total = 0
        for a, b in zip(points, points[1:]):
            total += abs(a[0] - b[0]) + abs(a[1] - b[1])
        return total
