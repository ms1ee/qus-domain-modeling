"""Grid-based path planning for riders on the street map.

The map is 800x800 units divided into an 8x8 grid of 100x100 cells. Streets
lie on the grid lines (coordinates that are multiples of 100). Restaurant and
customer locations are grid intersections. Riders always move along streets,
turning only at intersections, which keeps every route on the road network.
"""

import logging

logger = logging.getLogger(__name__)

CELL_SIZE = 100
GRID_DIMENSION = 8
MAX_ROUTE_STEPS = 10000


def to_grid_origin(x, y):
    """Snap a coordinate to the top-left corner of its grid cell.

    Args:
        x (int): X coordinate in the range 0-800.
        y (int): Y coordinate in the range 0-800.

    Returns:
        tuple[int, int]: The snapped (x, y) coordinate.
    """
    return (int(x) // CELL_SIZE) * CELL_SIZE, (int(y) // CELL_SIZE) * CELL_SIZE


class PathPlanner:
    """Plans street-following routes on the grid map.

    Movement rule: when the rider is on a horizontal street (y on a grid line)
    and not yet in the target column, it moves horizontally; otherwise, when it
    is on a vertical street (x on a grid line) and not yet in the target row, it
    moves vertically. This yields right-angle turns only at intersections and a
    deterministic path, which avoids deadlocks between riders.

    Attributes:
        grid_dimension (int): Number of cells per side.
        cell_size (int): Size of one cell in map units.
        map_size (int): Total map size in map units.
    """

    def __init__(self, grid_dimension=GRID_DIMENSION, cell_size=CELL_SIZE):
        """Create a path planner.

        Args:
            grid_dimension (int): Number of cells per side.
            cell_size (int): Size of one cell in map units.
        """
        self.grid_dimension = grid_dimension
        self.cell_size = cell_size
        self.map_size = grid_dimension * cell_size

    def is_on_street(self, x, y):
        """Return True if the point lies on a street (grid line).

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            bool: True when x or y is a multiple of the cell size.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x, y):
        """Return True if the point is a grid intersection.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            bool: True when both coordinates are multiples of the cell size.
        """
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def is_special_case(self, x, y, tx, ty):
        """Return True when the rider is directly above or below the target.

        In this case the rider only needs to move vertically along the target
        column.

        Args:
            x (int): Current X coordinate.
            y (int): Current Y coordinate.
            tx (int): Target X coordinate.
            ty (int): Target Y coordinate.

        Returns:
            bool: True if the rider shares the target column but not the row.
        """
        return x == tx and y != ty

    def _nudge(self, value):
        """Move a value one unit toward the nearest grid line.

        Args:
            value (int): Coordinate that is off the street grid.

        Returns:
            int: The coordinate moved by one unit.
        """
        remainder = value % self.cell_size
        if remainder <= self.cell_size // 2:
            street = value - remainder
        else:
            street = value - remainder + self.cell_size
        return value + 1 if street > value else value - 1

    def next_step(self, x, y, tx, ty):
        """Return the next single-unit position on the way to a target.

        Args:
            x (int): Current X coordinate.
            y (int): Current Y coordinate.
            tx (int): Target X coordinate.
            ty (int): Target Y coordinate.

        Returns:
            tuple[int, int]: The next position (one unit along a street).
        """
        if (x, y) == (tx, ty):
            return x, y
        cs = self.cell_size
        if y % cs == 0 and x != tx:
            return (x + 1 if tx > x else x - 1), y
        if x % cs == 0 and y != ty:
            return x, (y + 1 if ty > y else y - 1)
        # Recovery path: the point is off the street grid.
        logger.warning("Off-street position (%s, %s); nudging toward street", x, y)
        if y % cs:
            return x, self._nudge(y)
        if x % cs:
            return self._nudge(x), y
        return x, y

    def plan_route(self, start, stops):
        """Compute the full street route visiting the stops in order.

        The stops are visited as one continuous path (for example restaurant
        then customer), so consecutive legs share their junction point.

        Args:
            start (tuple[int, int]): Starting position.
            stops (list[tuple[int, int]]): Ordered destinations.

        Returns:
            list[tuple[int, int]]: Every unit position on the route, starting
            with ``start``.

        Raises:
            RuntimeError: If the route exceeds the safety step limit.
        """
        current = (int(start[0]), int(start[1]))
        path = [current]
        for stop in stops:
            target = (int(stop[0]), int(stop[1]))
            steps = 0
            while current != target:
                current = self.next_step(current[0], current[1], target[0], target[1])
                path.append(current)
                steps += 1
                if steps > MAX_ROUTE_STEPS:
                    raise RuntimeError("Route planning exceeded step limit")
        return path

    @staticmethod
    def route_distance(path):
        """Return the number of unit steps in a route.

        Args:
            path (list[tuple[int, int]]): Route as returned by ``plan_route``.

        Returns:
            int: Distance in map units.
        """
        return max(len(path) - 1, 0)

    @staticmethod
    def estimate_ticks(distance, speed):
        """Estimate the number of ticks needed to cover a distance.

        Args:
            distance (int): Distance in map units.
            speed (int): Speed in units per tick.

        Returns:
            int: Ticks needed (rounded up).

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return -(-int(distance) // int(speed))
