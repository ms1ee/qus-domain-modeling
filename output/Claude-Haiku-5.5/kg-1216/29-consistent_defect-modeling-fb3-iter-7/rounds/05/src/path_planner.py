"""Grid map definition and street-following path planning.

The map is an 800x800 coordinate system split into an 8x8 grid of 100x100
cells. Lines whose x or y coordinate is a multiple of 100 are streets.
Cell centres (x % 100 == 50) are restaurant and customer locations.
Riders prefer to travel along streets and make right-angle turns.
"""

import logging

logger = logging.getLogger(__name__)


class GridMap:
    """Coordinate system description for the delivery map.

    Attributes:
        map_size: Edge length of the square map in units (800).
        cell_size: Edge length of one grid cell in units (100).
        grid_dimension: Number of cells along one axis (8).
    """

    def __init__(self, map_size=800, cell_size=100):
        """Create a grid map.

        Args:
            map_size: Map edge length in units.
            cell_size: Grid cell edge length in units.

        Raises:
            ValueError: If the map size is not a multiple of the cell size.
        """
        if cell_size <= 0 or map_size % cell_size != 0:
            raise ValueError("map_size must be a positive multiple of cell_size")
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size

    def is_street(self, x, y):
        """Return True if the point lies on a street line.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def cell_center(self, value):
        """Convert a raw coordinate into the centre of its grid cell.

        Implements ``center = (value // 100) * 100 + 50`` with the index
        clamped to the valid grid range, so values such as 800 map to the
        last cell.

        Args:
            value: Raw coordinate.

        Returns:
            Integer coordinate of the cell centre.
        """
        index = min(max(int(value) // self.cell_size, 0), self.grid_dimension - 1)
        return index * self.cell_size + self.cell_size // 2

    def is_inside(self, x, y):
        """Return True if the point lies within the map bounds."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size


class PathPlanner:
    """Grid-based route planner for riders.

    Rules:
        * Movement is horizontal or vertical only (right-angle turns).
        * When both axes differ, the planner chooses the corner that lies on
          a street, so the rider travels along streets as much as possible.
        * Special case: when the rider is directly above or below the target
          (same x), it moves straight along the vertical line.
    """

    def __init__(self, grid_map=None):
        """Create a planner bound to a grid map.

        Args:
            grid_map: GridMap instance; a default 800x800 map is used if None.
        """
        self.grid_map = grid_map or GridMap()
        self.grid_size = self.grid_map.grid_dimension

    def next_waypoint(self, x, y, tx, ty):
        """Return the next point to travel toward on the way to the target.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.

        Returns:
            (x, y) tuple of the immediate waypoint. This is the target itself
            when the rider is already aligned with it on one axis; otherwise
            it is the corner that lies on a street.
        """
        if x == tx or y == ty:
            return tx, ty
        cell = self.grid_map.cell_size
        if y % cell == 0:
            # Travel horizontally along the street y, then turn at x = tx.
            return tx, y
        if x % cell == 0:
            # Travel vertically along the street x, then turn at y = ty.
            return x, ty
        return tx, y

    def step(self, x, y, tx, ty, speed):
        """Advance a position by up to ``speed`` units toward the target.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.
            speed: Maximum distance (Manhattan) to travel this tick.

        Returns:
            Tuple (new_x, new_y, special_case) where special_case is True when
            the rider is moving directly above or below the target.
        """
        remaining = max(int(speed), 0)
        while remaining > 0 and (x, y) != (tx, ty):
            gx, gy = self.next_waypoint(x, y, tx, ty)
            if x != gx:
                delta = min(remaining, abs(gx - x))
                x += delta if gx > x else -delta
            elif y != gy:
                delta = min(remaining, abs(gy - y))
                y += delta if gy > y else -delta
            else:
                break
            remaining -= delta
        special = x == tx and y != ty
        return x, y, special

    def plan(self, x, y, tx, ty):
        """Compute the waypoint list from a start point to a target.

        Args:
            x: Start X coordinate.
            y: Start Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.

        Returns:
            List of (x, y) waypoints, excluding the start and ending with the
            target. Empty if the start equals the target.
        """
        waypoints = []
        current = (x, y)
        guard = 0
        while current != (tx, ty) and guard < 4:
            current = self.next_waypoint(current[0], current[1], tx, ty)
            waypoints.append(current)
            guard += 1
        return waypoints

    @staticmethod
    def path_length(points):
        """Return the total Manhattan length of a polyline of points.

        Args:
            points: Sequence of (x, y) tuples.
        """
        total = 0
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            total += abs(x2 - x1) + abs(y2 - y1)
        return total
