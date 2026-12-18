"""Grid-based path planning that prioritises travel along streets.

Streets are the grid lines: a point ``(x, y)`` is on a street when ``x`` or
``y`` is a multiple of the cell size. Movement is always horizontal or
vertical (right-angle turns only). Restaurant and customer locations are
intersections, so an L-shaped route is always street-bound.
"""

import logging

import config

LOGGER = logging.getLogger(__name__)


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Computes street-following movement and multi-stop routes.

    Attributes:
        grid_size: Number of cells per axis.
        cell_size: Size of a cell in units.
        map_size: Total map size in units.
    """

    def __init__(self, grid_size=None, cell_size=None):
        self.grid_size = config.GRID_CELLS if grid_size is None else grid_size
        self.cell_size = config.CELL_SIZE if cell_size is None else cell_size
        self.map_size = self.grid_size * self.cell_size

    def is_street_point(self, x, y):
        """Return True when the point lies on a street (grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x, y):
        """Return True when the point is a grid intersection."""
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def snap_to_street(self, x, y):
        """Move an off-street point vertically onto the nearest street.

        Points already on a street are returned unchanged.
        """
        if self.is_street_point(x, y):
            return x, y
        size = self.cell_size
        snapped_y = int(round(y / size)) * size
        snapped_y = min(max(snapped_y, 0), self.map_size)
        return x, snapped_y

    def next_position(self, x, y, tx, ty, speed):
        """Advance from ``(x, y)`` toward ``(tx, ty)`` by at most ``speed``.

        Movement rules, in priority order:
          1. Directly above/below the target: move straight vertically.
          2. Directly left/right of the target: move straight horizontally.
          3. On a horizontal street: move horizontally.
          4. On a vertical street: move vertically.
          5. Off street: first reach the nearest horizontal street.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance in units for this tick.

        Returns:
            tuple[int, int]: New position after this tick.
        """
        size = self.cell_size
        cx, cy = int(x), int(y)
        remaining = int(speed)
        while remaining > 0 and (cx, cy) != (tx, ty):
            if cx == tx:
                # Special case: directly above or below the target.
                step = min(remaining, abs(ty - cy))
                cy += _sign(ty - cy) * step
            elif cy == ty:
                # Special case: directly beside the target.
                step = min(remaining, abs(tx - cx))
                cx += _sign(tx - cx) * step
            elif cy % size == 0:
                step = min(remaining, abs(tx - cx))
                cx += _sign(tx - cx) * step
            elif cx % size == 0:
                step = min(remaining, abs(ty - cy))
                cy += _sign(ty - cy) * step
            else:
                snapped_y = int(round(cy / size)) * size
                step = min(remaining, abs(snapped_y - cy))
                cy += _sign(snapped_y - cy) * step
            remaining -= step
        return cx, cy

    def plan_segment(self, start, goal):
        """Return the corner points of a street-bound route ``start -> goal``.

        The route begins with the snapped start (if the start is off-street)
        and ends with ``goal``. Horizontal-first is used when the start lies on
        a horizontal street, otherwise vertical-first.

        Args:
            start: ``(x, y)`` starting point.
            goal: ``(x, y)`` destination point.

        Returns:
            list[tuple[int, int]]: Waypoints after ``start``.
        """
        sx, sy = start
        gx, gy = goal
        snapped = self.snap_to_street(sx, sy)
        corners = []
        if snapped != (sx, sy):
            corners.append(snapped)
        px, py = snapped
        if py % self.cell_size == 0:
            corners.append((gx, py))
        else:
            corners.append((px, gy))
        corners.append((gx, gy))
        result = []
        last = (sx, sy)
        for point in corners:
            if point != last:
                result.append(point)
                last = point
        return result

    def plan_route(self, start, stops):
        """Plan a continuous route through an ordered list of stops.

        The stop order is kept as given (pickup first, then delivery); the
        route is the concatenation of street-bound segments.

        Args:
            start: ``(x, y)`` starting point of the rider.
            stops: Ordered list of ``(x, y)`` destinations.

        Returns:
            list[tuple[int, int]]: Waypoints, starting with ``start``.
        """
        route = [tuple(start)]
        current = tuple(start)
        for stop in stops:
            stop = tuple(stop)
            for point in self.plan_segment(current, stop):
                if point != route[-1]:
                    route.append(point)
            current = stop
        return route

    @staticmethod
    def route_length(points):
        """Return the total street distance along a list of waypoints."""
        total = 0
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            total += abs(x2 - x1) + abs(y2 - y1)
        return total
