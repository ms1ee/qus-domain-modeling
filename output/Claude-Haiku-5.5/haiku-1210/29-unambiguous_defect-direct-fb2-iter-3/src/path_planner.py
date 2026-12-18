"""Grid-based path planning for riders moving on the street network.

Streets are the grid lines: a point is on a street when its x or y coordinate
is a multiple of CELL_SIZE. Location nodes are points where both coordinates
are multiples of CELL_SIZE. Riders spawn on the interior of a street and
travel along streets; an off-street start first steps onto the nearest street.
"""

import config

CELL = config.CELL_SIZE


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Stateless helper providing street-following pathfinding utilities."""

    @staticmethod
    def snap_to_grid(value):
        """Snap a coordinate to the nearest multiple of CELL_SIZE inside the map.

        Args:
            value: Raw coordinate (any integer).

        Returns:
            An integer multiple of CELL_SIZE within [COORD_MIN, COORD_MAX].
        """
        snapped = ((int(value) + CELL // 2) // CELL) * CELL
        return max(config.COORD_MIN, min(config.COORD_MAX, snapped))

    @staticmethod
    def is_on_road(x, y):
        """Return True if the point lies on a street (grid line)."""
        return x % CELL == 0 or y % CELL == 0

    @staticmethod
    def is_location(x, y):
        """Return True if the point is a restaurant/customer location node."""
        return x % CELL == 0 and y % CELL == 0

    @staticmethod
    def is_cell_center(x, y):
        """Return True if the point is the center of a grid cell (off-road)."""
        return x % CELL == CELL // 2 and y % CELL == CELL // 2

    @staticmethod
    def initial_road_position(rider_id):
        """Return the deterministic spawn point for a rider.

        Riders spawn on the interior of a vertical street (x a multiple of 100,
        y at a mid-block position), so they are on a road and not at a
        location node.

        Args:
            rider_id: Non-negative integer rider identifier.

        Returns:
            Tuple (x, y) of the starting location.
        """
        index = rider_id % (config.GRID_SIZE * (config.GRID_SIZE - 1))
        column = index % (config.GRID_SIZE - 1) + 1
        row = index // (config.GRID_SIZE - 1)
        return (CELL * column, CELL // 2 + CELL * row)

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def next_position(current, target, budget):
        """Advance from ``current`` toward ``target`` along streets.

        Movement rules:
            * An off-street point first moves along y to the nearest horizontal street.
            * On a horizontal street, move along x toward the target column.
            * Otherwise (on a vertical street), move along y toward the target row.

        Args:
            current: Tuple (x, y) current position.
            target: Tuple (x, y) destination (a location node).
            budget: Maximum number of units to travel this tick.

        Returns:
            Tuple ((new_x, new_y), units_moved).
        """
        x, y = current
        tx, ty = target
        moved = 0
        remaining = int(budget)
        while remaining > 0 and (x, y) != (tx, ty):
            if x % CELL != 0 and y % CELL != 0:
                ny = PathPlanner.snap_to_grid(y)
                step = min(remaining, abs(ny - y))
                y += _sign(ny - y) * step
            elif x != tx and y % CELL == 0:
                step = min(remaining, abs(tx - x))
                x += _sign(tx - x) * step
            elif y != ty and x % CELL == 0:
                step = min(remaining, abs(ty - y))
                y += _sign(ty - y) * step
            else:
                break
            if step == 0:
                break
            remaining -= step
            moved += step
        return (x, y), moved

    @staticmethod
    def plan_path(start, end):
        """Return the corner points of a street route from ``start`` to ``end``.

        An off-street start first moves to the nearest horizontal street (the
        same rule used by ``next_position``). Then a rider on a horizontal
        street turns at the target column, otherwise it turns at the target row.

        Args:
            start: Tuple (x, y).
            end: Tuple (x, y), normally a location node.

        Returns:
            List of tuples, including ``start`` and ``end``.
        """
        sx, sy = start
        ex, ey = end
        if sx % CELL != 0 and sy % CELL != 0:
            street_start = (sx, PathPlanner.snap_to_grid(sy))
            return [start] + PathPlanner.plan_path(street_start, end)
        if sx == ex or sy == ey:
            return [start, end]
        if sy % CELL == 0:
            corner = (ex, sy)
        else:
            corner = (sx, ey)
        return [start, corner, end]

    @staticmethod
    def plan_route(start, restaurant, customer):
        """Return the continuous route start -> restaurant -> customer.

        Args:
            start: Tuple (x, y) of the rider's current position.
            restaurant: Tuple (x, y) pickup location.
            customer: Tuple (x, y) delivery location.

        Returns:
            List of corner points for the whole trip.
        """
        first = PathPlanner.plan_path(start, restaurant)
        second = PathPlanner.plan_path(restaurant, customer)
        return first + second[1:]

    @staticmethod
    def route_length(points):
        """Return the total street length of a list of corner points."""
        return sum(PathPlanner.manhattan(a, b) for a, b in zip(points, points[1:]))

    @staticmethod
    def sample_segment(a, b):
        """Return densely sampled points along an axis-aligned segment.

        Args:
            a: Tuple (x, y) segment start.
            b: Tuple (x, y) segment end.

        Returns:
            List of integer tuples from ``a`` to ``b`` inclusive.
        """
        dist = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
        steps = max(1, dist // 10)
        points = []
        for i in range(steps + 1):
            t = i / steps
            points.append((round(a[0] + (b[0] - a[0]) * t),
                           round(a[1] + (b[1] - a[1]) * t)))
        return points
