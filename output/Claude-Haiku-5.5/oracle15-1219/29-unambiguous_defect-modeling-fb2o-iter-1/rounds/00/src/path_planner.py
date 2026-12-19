"""Grid-based path planning on the 8x8 street map.

The map is 800x800 units divided into 100-unit cells. Restaurants and
customers sit on intersections (coordinates that are multiples of 100).
All riders travel along streets, which are the grid lines.
"""

import logging

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 cells per side

logger = logging.getLogger(__name__)


def clamp(value, low=0, high=MAP_SIZE):
    """Clamp ``value`` into the inclusive range ``[low, high]``."""
    return max(low, min(high, value))


def manhattan(a, b):
    """Return the Manhattan distance between two (x, y) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_intersection(x, y):
    """Return True if (x, y) is a valid intersection on the 8x8 grid."""
    return (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE
            and x % CELL_SIZE == 0 and y % CELL_SIZE == 0)


def is_on_street(x, y):
    """Return True if (x, y) lies on a street (a grid line)."""
    return (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE
            and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0))


class PathPlanner:
    """Computes street-following routes between intersections."""

    def __init__(self):
        """Create a planner for the standard 800x800 map."""
        self.map_size = MAP_SIZE
        self.cell_size = CELL_SIZE

    def intersections(self):
        """Return every intersection on the map as a list of (x, y) tuples."""
        steps = range(0, MAP_SIZE + 1, CELL_SIZE)
        return [(x, y) for x in steps for y in steps]

    def spawn_point(self, rider_id):
        """Return a deterministic, well-spread starting intersection for a rider.

        Args:
            rider_id: Unique rider identifier.

        Returns:
            tuple: (x, y) on a road.
        """
        points = self.intersections()
        return points[(int(rider_id) * 13) % len(points)]

    def plan(self, start, goal, avoid=None):
        """Plan a right-angle route from ``start`` to ``goal``.

        Straight routes are used when both points share a grid line.
        Otherwise the planner chooses one of two L-shaped corners and avoids
        corners occupied by other riders when possible.

        Args:
            start: (x, y) intersection where the route begins.
            goal: (x, y) intersection where the route ends.
            avoid: Optional set of (x, y) points to avoid as corners.

        Returns:
            list[tuple]: Waypoints after ``start``, ending at ``goal``.

        Raises:
            ValueError: If either endpoint is not an intersection.
        """
        sx, sy = start
        gx, gy = goal
        if not (is_intersection(sx, sy) and is_intersection(gx, gy)):
            raise ValueError(f"Route endpoints must be intersections: {start} -> {goal}")
        if sx == gx or sy == gy:
            return [(gx, gy)]
        avoid = avoid or set()
        horizontal_first = (gx, sy)
        vertical_first = (sx, gy)
        if horizontal_first not in avoid or vertical_first in avoid:
            corner = horizontal_first
        else:
            corner = vertical_first
        return [corner, (gx, gy)]

    def plan_route(self, start, stops, avoid=None):
        """Plan a continuous route through several stops in order.

        Args:
            start: (x, y) current position.
            stops: list of ((x, y), label) pairs. ``label`` marks stop type,
                e.g. "restaurant" or "customer"; it is attached to the
                waypoint where that stop is reached.
            avoid: Optional set of (x, y) points to avoid as corners.

        Returns:
            list[tuple]: Triples (x, y, label) where label is None for
            ordinary waypoints.
        """
        route = []
        current = (int(start[0]), int(start[1]))
        for point, label in stops:
            target = (int(point[0]), int(point[1]))
            legs = self.plan(current, target, avoid)
            for index, (x, y) in enumerate(legs):
                is_last = index == len(legs) - 1
                route.append((x, y, label if is_last else None))
            current = target
        return route
