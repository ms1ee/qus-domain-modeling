"""Grid-based path planning on the 8x8 street map.

Streets are the grid lines where x or y is a multiple of the cell size.
Routes are axis-aligned polylines that stay on streets. Restaurants and
customers are always intersections (both coordinates are multiples of the
cell size), so every planned corner lies on a street.
"""

from config import CELL_SIZE, GRID_DIMENSION


class PathPlanner:
    """Plans street-following routes between grid points."""

    def __init__(self, grid_dimension=GRID_DIMENSION, cell_size=CELL_SIZE):
        """Create a planner for the given grid.

        Args:
            grid_dimension (int): Number of cells per side.
            cell_size (int): Size of one cell in map units.
        """
        self.grid_dimension = grid_dimension
        self.cell_size = cell_size
        self.map_size = grid_dimension * cell_size

    def is_in_bounds(self, x, y):
        """Return True if the point lies inside the map."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_on_road(self, x, y):
        """Return True if the point lies on a street (grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x, y):
        """Return True if the point is a street intersection."""
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def plan_route(self, start, goal):
        """Compute street-following waypoints from ``start`` to ``goal``.

        The route prefers the street the current point already lies on:
        if the start is on a horizontal street the rider moves horizontally
        first, otherwise vertically first. A goal that is directly above or
        below (or beside) the start yields a single straight segment.

        Args:
            start (tuple[int, int]): Current position on a street.
            goal (tuple[int, int]): Destination intersection.

        Returns:
            list[tuple[int, int]]: Waypoints after ``start``, ending at
            ``goal``. Empty if the start already equals the goal.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]
        if sy % self.cell_size == 0:
            corner = (gx, sy)
        else:
            corner = (sx, gy)
        return [corner, (gx, gy)]

    def build_route(self, start, stops):
        """Build a full polyline visiting ``stops`` in order.

        Args:
            start (tuple[int, int]): Starting position.
            stops (list[tuple[int, int]]): Ordered destinations.

        Returns:
            list[tuple[int, int]]: Points including ``start`` as the first item.
        """
        points = [tuple(start)]
        current = tuple(start)
        for stop in stops:
            stop = tuple(stop)
            for waypoint in self.plan_route(current, stop):
                points.append(waypoint)
            current = stop
        return points

    @staticmethod
    def route_length(points):
        """Return the total Manhattan length of a polyline.

        Args:
            points (list[tuple[int, int]]): Polyline including start point.

        Returns:
            int: Total travel distance in map units.
        """
        total = 0
        for index in range(1, len(points)):
            ax, ay = points[index - 1]
            bx, by = points[index]
            total += abs(bx - ax) + abs(by - ay)
        return total

    def random_road_point(self, rng):
        """Pick a random point located on a street.

        Args:
            rng (random.Random): Random generator used for the choice.

        Returns:
            tuple[int, int]: A point on a horizontal or vertical street.
        """
        line = rng.randint(0, self.grid_dimension) * self.cell_size
        along = rng.randint(0, self.map_size)
        if rng.random() < 0.5:
            return (along, line)
        return (line, along)
