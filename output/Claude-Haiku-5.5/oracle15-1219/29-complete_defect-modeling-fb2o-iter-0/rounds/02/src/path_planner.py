"""Grid-based path planning for the 8x8 delivery map.

The 800x800 map is divided into 8x8 cells of 100x100 units. Streets run
through the centre line of every cell, so a point is on a street when its
x or y coordinate lies on a cell centre line (``coord % 100 == 50``).
Riders always move along streets: horizontal moves first, then vertical.
"""

import logging

from config import CONFIG

logger = logging.getLogger(__name__)


def manhattan(point_a, point_b):
    """Return the Manhattan distance between two (x, y) points."""
    return abs(point_a[0] - point_b[0]) + abs(point_a[1] - point_b[1])


class Path:
    """An ordered list of waypoints together with its total length."""

    def __init__(self, waypoints):
        """Create a path from a sequence of (x, y) waypoints.

        Args:
            waypoints: Iterable of (x, y) tuples.
        """
        self.waypoints = [tuple(point) for point in waypoints]
        self.length = sum(
            manhattan(a, b)
            for a, b in zip(self.waypoints, self.waypoints[1:])
        )


class PathPlanner:
    """Plans street-following routes and computes single-tick movement."""

    def __init__(self):
        """Read grid dimensions from the active configuration."""
        self.grid_size = int(CONFIG["grid_size"])
        self.cell_size = int(CONFIG["cell_size"])
        self.map_size = self.grid_size * self.cell_size

    def cell_index(self, value):
        """Return the grid index (0..grid_size-1) containing a coordinate.

        Values outside the map are clamped to the nearest edge cell.
        """
        index = max(int(value), 0) // self.cell_size
        return min(index, self.grid_size - 1)

    def cell_center(self, value):
        """Convert a coordinate to the centre of its cell.

        Implements ``center = (value // 100) * 100 + 50``.
        """
        return self.cell_index(value) * self.cell_size + self.cell_size // 2

    def snap(self, point):
        """Snap an (x, y) point to the centre of its grid cell."""
        return (self.cell_center(point[0]), self.cell_center(point[1]))

    def is_street(self, x, y):
        """Return True when the point lies on a street centre line."""
        half = self.cell_size // 2
        return x % self.cell_size == half or y % self.cell_size == half

    def plan(self, start, goal):
        """Plan a street-following path from ``start`` to ``goal``.

        The path travels horizontally along the start street, then turns
        once (right angle) onto the goal street.

        Args:
            start: (x, y) start point.
            goal: (x, y) destination point.

        Returns:
            A :class:`Path` instance.
        """
        start = tuple(start)
        goal = tuple(goal)
        waypoints = [start]
        if start[0] != goal[0] and start[1] != goal[1]:
            waypoints.append((goal[0], start[1]))
        if waypoints[-1] != goal:
            waypoints.append(goal)
        return Path(waypoints)

    def step(self, x, y, target_x, target_y, budget):
        """Advance a position toward a target by up to ``budget`` units.

        Movement is horizontal until the x coordinate matches the target,
        then vertical. Leftover budget carries over into the second axis,
        so a rider can turn a corner within one tick.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target_x: Target x coordinate.
            target_y: Target y coordinate.
            budget: Maximum units to travel this tick.

        Returns:
            Tuple ``(new_x, new_y, special_case)``. ``special_case`` is True
            when the rider is directly above or below the target and moves
            straight along the column.
        """
        special_case = x == target_x and y != target_y
        remaining = max(int(budget), 0)
        cur_x, cur_y = x, y
        while remaining > 0 and (cur_x, cur_y) != (target_x, target_y):
            if cur_x != target_x:
                move = min(remaining, abs(target_x - cur_x))
                cur_x += move if target_x > cur_x else -move
            else:
                move = min(remaining, abs(target_y - cur_y))
                cur_y += move if target_y > cur_y else -move
            remaining -= move
        return cur_x, cur_y, special_case
