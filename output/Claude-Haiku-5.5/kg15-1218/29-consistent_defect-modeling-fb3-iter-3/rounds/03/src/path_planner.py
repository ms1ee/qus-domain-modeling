"""Grid-based path planning for riders.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Streets are the grid lines where x or y is a multiple of the cell
size. Riders prefer to travel along streets, using right-angle turns and
straight-line movement.

Special cases:
    * Target directly above/below (same x) or left/right (same y): the rider
      moves in a straight line and ``special_case`` is reported as True.
    * Multi-destination routes are built as one continuous polyline through
      the waypoints (rider -> restaurant -> customer).

Conflict handling: riders do not block each other on the map, so they may
share cells. Movement is deterministic and always makes progress toward the
target, so no deadlock can occur between riders.
"""

import math

from constants import CELL_SIZE, DISPLAY_STEP, MAP_SIZE


class GridMap:
    """Describes the 8x8 cell map and its street layout."""

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE):
        """Create a grid map.

        Args:
            map_size: Width and height of the coordinate system in units.
            cell_size: Width and height of one grid cell in units.

        Raises:
            ValueError: If the sizes are not positive or do not divide evenly.
        """
        if map_size <= 0 or cell_size <= 0 or map_size % cell_size != 0:
            raise ValueError("Invalid map or cell size")
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size

    def contains(self, x, y):
        """Return True if the point lies inside the map."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_street(self, x, y):
        """Return True if the point lies on a street (grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def snap(self, value):
        """Snap a single coordinate to the top-left corner of its cell.

        The value is clamped to the map range first.

        Args:
            value: Raw coordinate.

        Returns:
            The grid-aligned coordinate, e.g. 234 -> 200.
        """
        clamped = max(0, min(self.map_size, int(value)))
        return min(self.map_size, (clamped // self.cell_size) * self.cell_size)

    def snap_point(self, point):
        """Snap an (x, y) point to grid coordinates."""
        return (self.snap(point[0]), self.snap(point[1]))


class PathPlanner:
    """Computes rider movement steps and routes on the grid."""

    def __init__(self, grid_map=None):
        """Create a planner.

        Args:
            grid_map: Optional GridMap; a default 800x800 map is used otherwise.
        """
        self.grid_map = grid_map or GridMap()
        self.grid_size = self.grid_map.grid_dimension
        self.cell_size = self.grid_map.cell_size

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two (x, y) points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def euclidean(a, b):
        """Return the Euclidean distance between two (x, y) points."""
        return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2)

    @staticmethod
    def _step(current, target, speed):
        """Move ``current`` toward ``target`` by at most ``speed`` units."""
        delta = target - current
        if abs(delta) <= speed:
            return target
        return current + speed if delta > 0 else current - speed

    def _prefers_horizontal(self, x, y):
        """Decide whether the next move should be horizontal.

        Riders stay on the street they are on. If on a horizontal street the
        rider moves horizontally; otherwise, if on a vertical street, it moves
        vertically. Off-street positions default to horizontal movement.
        """
        if y % self.cell_size == 0:
            return True
        if x % self.cell_size == 0:
            return False
        return True

    def next_position(self, x, y, tx, ty, speed):
        """Compute the next position of a rider moving toward a target.

        Args:
            x, y: Current position.
            tx, ty: Target position.
            speed: Maximum movement in units for this tick.

        Returns:
            Tuple (new_x, new_y, special_case) where special_case is True when
            the rider is directly above/below or left/right of the target.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("Speed must be positive")
        if (x, y) == (tx, ty):
            return x, y, False
        if x == tx:
            # Directly above or below the target: straight vertical movement.
            return x, self._step(y, ty, speed), True
        if y == ty:
            # Directly left or right of the target: straight horizontal movement.
            return self._step(x, tx, speed), y, True
        if self._prefers_horizontal(x, y):
            return self._step(x, tx, speed), y, False
        return x, self._step(y, ty, speed), False

    def build_route(self, start, waypoints, step=DISPLAY_STEP):
        """Build a continuous street route through the waypoints.

        Each leg moves horizontally first, then vertically, sampling a point
        every ``step`` units.

        Args:
            start: Starting (x, y) point.
            waypoints: Ordered list of (x, y) destinations.
            step: Sampling distance in units.

        Returns:
            List of (x, y) points, beginning with ``start``.
        """
        route = [tuple(start)]
        cur = tuple(start)
        for wp in waypoints:
            wp = (int(wp[0]), int(wp[1]))
            x, y = cur
            while x != wp[0]:
                x = self._step(x, wp[0], step)
                route.append((x, y))
            while y != wp[1]:
                y = self._step(y, wp[1], step)
                route.append((x, y))
            cur = wp
        return route

    def route_length(self, start, waypoints):
        """Return the total Manhattan length of a route through waypoints."""
        total = 0
        cur = tuple(start)
        for wp in waypoints:
            total += self.manhattan(cur, wp)
            cur = tuple(wp)
        return total

    @staticmethod
    def estimate_ticks(distance, speed):
        """Return the number of ticks needed to cover ``distance``.

        Args:
            distance: Distance in units.
            speed: Speed in units per tick (must be positive).

        Returns:
            Ceiling of distance / speed, or 0 for zero distance.
        """
        if distance <= 0:
            return 0
        if speed <= 0:
            raise ValueError("Speed must be positive")
        return -(-distance // speed)
