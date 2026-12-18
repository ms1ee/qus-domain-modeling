"""Grid-based path planning for riders on the street map.

The map is an 800x800 coordinate system divided into 100x100 cells.
Points whose coordinates are multiples of the cell size lie on streets.
Riders move along streets using right-angle turns and straight lines.
"""

import logging

from config import SETTINGS

logger = logging.getLogger(__name__)


class PathPlanner:
    """Compute and execute right-angle, street-first routes.

    Attributes:
        cell_size (int): Edge length of one grid cell in units.
        map_size (int): Edge length of the whole map in units.
        grid_size (int): Number of cells along one map edge.
    """

    def __init__(self, cell_size=None, map_size=None):
        """Create a planner.

        Args:
            cell_size: Grid cell size. Defaults to the configured value.
            map_size: Map edge length. Defaults to the configured value.
        """
        self.cell_size = cell_size or SETTINGS["cell_size"]
        self.map_size = map_size or SETTINGS["map_size"]
        self.grid_size = self.map_size // self.cell_size

    def snap_to_cell(self, value):
        """Snap a coordinate to the top-left corner of its grid cell.

        Args:
            value: Integer coordinate in the range 0-1000.

        Returns:
            The cell's top-left coordinate, clamped to the map boundary.
        """
        snapped = (int(value) // self.cell_size) * self.cell_size
        return min(max(0, snapped), self.map_size)

    def is_on_street(self, x, y):
        """Return True if the point lies on a street (grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_in_bounds(self, x, y):
        """Return True if the point lies within the map boundary."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_directly_aligned(self, pos, goal):
        """Return True when the rider is directly above/below or beside the target.

        This is the special case where movement is a single straight line.
        """
        if pos == goal:
            return False
        return pos[0] == goal[0] or pos[1] == goal[1]

    def _next_waypoint(self, x, y, gx, gy):
        """Return the next corner (or the goal) on the route from (x, y).

        Horizontal-first when the current position lies on a horizontal
        street, otherwise vertical-first. This keeps the rider on streets.
        """
        if x == gx or y == gy:
            return gx, gy
        if y % self.cell_size == 0:
            return gx, y
        return x, gy

    def plan_route(self, start, goal):
        """Compute the list of waypoints from ``start`` to ``goal``.

        Args:
            start: (x, y) tuple of the starting point.
            goal: (x, y) tuple of the destination.

        Returns:
            A list of (x, y) tuples beginning with ``start`` and ending with
            ``goal``. Intermediate entries are right-angle corners.
        """
        current = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        points = [current]
        while current != goal:
            waypoint = self._next_waypoint(current[0], current[1], goal[0], goal[1])
            if waypoint == current:
                logger.error("Path planning stalled at %s", current)
                break
            points.append(waypoint)
            current = waypoint
        return points

    @staticmethod
    def route_length(points):
        """Return the total Manhattan length of a polyline of waypoints."""
        total = 0
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            total += abs(x2 - x1) + abs(y2 - y1)
        return total

    def advance(self, pos, goal, speed):
        """Move from ``pos`` toward ``goal`` by at most ``speed`` units.

        Movement follows the street-first route and stops early when the
        goal is reached.

        Args:
            pos: Current (x, y) position.
            goal: Target (x, y) position.
            speed: Maximum distance to travel this tick.

        Returns:
            The new (x, y) position as a tuple.
        """
        x, y = pos
        gx, gy = goal
        remaining = max(0, int(speed))
        while remaining > 0 and (x, y) != (gx, gy):
            wx, wy = self._next_waypoint(x, y, gx, gy)
            if x != wx:
                step = min(remaining, abs(wx - x))
                x += step if wx > x else -step
            else:
                step = min(remaining, abs(wy - y))
                y += step if wy > y else -step
            remaining -= step
        return x, y
