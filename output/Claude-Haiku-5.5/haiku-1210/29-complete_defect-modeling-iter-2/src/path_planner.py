"""Grid-based path planning for riders.

The city is an 8x8 grid of 100x100 unit cells on an 800x800 coordinate
system. Streets are the grid lines where x or y is a multiple of the cell
size. Routes are built from axis-aligned segments, preferring corners that
keep the rider on a street for as long as possible.
"""


class PathPlanner:
    """Plans axis-aligned routes on the street grid.

    Attributes:
        grid_size (int): Number of cells per side (8).
        cell_size (int): Size of one cell in coordinate units (100).
        map_size (int): Total map side length in coordinate units.
    """

    def __init__(self, grid_size=8, cell_size=100):
        """Create a planner for the given grid.

        Args:
            grid_size: Number of grid cells along one axis.
            cell_size: Side length of one grid cell in units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size

    def is_street_x(self, x):
        """Return True if the vertical line at ``x`` is a street."""
        return x % self.cell_size == 0

    def is_street_y(self, y):
        """Return True if the horizontal line at ``y`` is a street."""
        return y % self.cell_size == 0

    def is_street(self, x, y):
        """Return True if the point ``(x, y)`` lies on a street line."""
        return self.is_street_x(x) or self.is_street_y(y)

    def plan(self, start, goal):
        """Plan a route from ``start`` to ``goal``.

        Special cases:
            * Same point: an empty list is returned.
            * Directly above/below or beside the goal: a straight line.

        Otherwise an L-shaped route is produced. The corner is chosen so that
        as many of the two legs as possible run along a street.

        Args:
            start: (x, y) starting point.
            goal: (x, y) destination point.

        Returns:
            List of (x, y) waypoints after ``start``, ending with ``goal``.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]

        horizontal_score = int(self.is_street_y(sy)) + int(self.is_street_x(gx))
        vertical_score = int(self.is_street_x(sx)) + int(self.is_street_y(gy))
        corner = (gx, sy) if horizontal_score >= vertical_score else (sx, gy)
        return [corner, (gx, gy)]

    def plan_order_route(self, start, restaurant, customer):
        """Build one continuous route: start -> restaurant -> customer.

        Each returned element is a tuple ``(x, y, tag)``. ``tag`` is
        ``"merchant"`` at the restaurant point, ``"customer"`` at the
        customer point and ``None`` for intermediate waypoints.

        Args:
            start: (x, y) current rider position.
            restaurant: (x, y) pickup point.
            customer: (x, y) delivery point.

        Returns:
            List of (x, y, tag) tuples.
        """
        route = []
        first_leg = self.plan(start, restaurant) or [tuple(restaurant)]
        route.extend(self._tag_leg(first_leg, "merchant"))
        second_leg = self.plan(restaurant, customer) or [tuple(customer)]
        route.extend(self._tag_leg(second_leg, "customer"))
        return route

    @staticmethod
    def _tag_leg(points, tag):
        """Attach ``tag`` to the last point of a leg."""
        tagged = [(x, y, None) for x, y in points[:-1]]
        last_x, last_y = points[-1]
        tagged.append((last_x, last_y, tag))
        return tagged

    @staticmethod
    def route_length(start, route):
        """Return the total Manhattan length of a route.

        Args:
            start: (x, y) point where the route begins.
            route: Sequence of (x, y, ...) tuples.

        Returns:
            Total distance in coordinate units as an integer.
        """
        total = 0
        cur_x, cur_y = start
        for point in route:
            x, y = point[0], point[1]
            total += abs(x - cur_x) + abs(y - cur_y)
            cur_x, cur_y = x, y
        return total
