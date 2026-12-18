"""Grid-based path planning for the food delivery simulator.

The map is an 800x800 coordinate system divided into an 8x8 grid of 100x100
cells. Cell centres lie at ``(index * 100) + 50``. Streets are the lines that
pass through cell centres, so every route is built from axis-aligned segments
that follow those streets. Right-angle turns happen at street intersections.
"""

import logging

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
CELL_CENTER_OFFSET = 50


def validate_coordinate(value, name="coordinate"):
    """Validate that a coordinate is an integer within the map range.

    Args:
        value: Coordinate value to check.
        name (str): Label used in error messages.

    Returns:
        int: The validated coordinate.

    Raises:
        ValueError: If the value is not an integer or is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} {value} is out of range 0-{MAP_SIZE}")
    return value


def to_cell_index(value):
    """Convert a map coordinate to a grid cell index in the range 0-7.

    Args:
        value (int): Map coordinate. Out-of-range values are clamped.

    Returns:
        int: Cell index along one axis.
    """
    clamped = min(max(int(value), 0), MAP_SIZE)
    return min(clamped // CELL_SIZE, GRID_SIZE - 1)


def to_cell_center(value):
    """Convert a map coordinate to the centre of its grid cell.

    Args:
        value (int): Map coordinate along one axis.

    Returns:
        int: ``(grid // 100) * 100 + 50`` for the containing cell.
    """
    return to_cell_index(value) * CELL_SIZE + CELL_CENTER_OFFSET


def to_cell_center_point(x, y):
    """Convert an (x, y) map point to the centre of its grid cell.

    Args:
        x (int): Map x coordinate.
        y (int): Map y coordinate.

    Returns:
        tuple[int, int]: The cell centre point.
    """
    return to_cell_center(x), to_cell_center(y)


def is_street_point(x, y):
    """Return True if the point lies on a street (a grid centre line).

    Args:
        x (int): Map x coordinate.
        y (int): Map y coordinate.

    Returns:
        bool: True when x or y lies on a street line.
    """
    return x % CELL_SIZE == CELL_CENTER_OFFSET or y % CELL_SIZE == CELL_CENTER_OFFSET


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a (tuple[int, int]): First point.
        b (tuple[int, int]): Second point.

    Returns:
        int: Manhattan distance in map units.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class GridCell:
    """A single 100x100 cell of the map grid."""

    def __init__(self, grid_x, grid_y):
        """Create a grid cell.

        Args:
            grid_x (int): Column index (0-7).
            grid_y (int): Row index (0-7).
        """
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.center_x = grid_x * CELL_SIZE + CELL_CENTER_OFFSET
        self.center_y = grid_y * CELL_SIZE + CELL_CENTER_OFFSET
        self.is_street = is_street_point(self.center_x, self.center_y)


class Grid:
    """The 8x8 grid of cells that make up the map."""

    def __init__(self, width=GRID_SIZE, height=GRID_SIZE):
        """Build the grid.

        Args:
            width (int): Number of columns.
            height (int): Number of rows.
        """
        self.width = width
        self.height = height
        self.cell_size = CELL_SIZE
        self.cells = [[GridCell(gx, gy) for gy in range(height)] for gx in range(width)]

    def cell_at(self, x, y):
        """Return the cell containing a map point.

        Args:
            x (int): Map x coordinate.
            y (int): Map y coordinate.

        Returns:
            GridCell: The containing cell.
        """
        return self.cells[to_cell_index(x)][to_cell_index(y)]


class PathPlanner:
    """Plans axis-aligned routes along streets through a list of stops.

    Route entries are tuples ``(x, y, event, order_id)``. Corner waypoints
    use ``None`` for both ``event`` and ``order_id``. Stop waypoints carry the
    event name that the rider logs when it arrives there.
    """

    def __init__(self, grid_size=GRID_SIZE, prefer_streets=True):
        """Create a planner.

        Args:
            grid_size (int): Number of cells per side of the grid.
            prefer_streets (bool): When True, corner choice avoids points that
                other riders occupy, which reduces path conflicts.
        """
        self.grid_size = grid_size
        self.prefer_streets = prefer_streets

    @staticmethod
    def is_straight(start, target):
        """Return True if start and target share an x or y coordinate.

        This is the special case where the target is directly above, below,
        left of, or right of the start, so a single straight street leg is used.

        Args:
            start (tuple[int, int]): Starting point.
            target (tuple[int, int]): Target point.

        Returns:
            bool: True for a straight, single-street movement.
        """
        return start[0] == target[0] or start[1] == target[1]

    def plan_stops(self, start, stops, occupied=None):
        """Plan a street route that visits the stops in order.

        Args:
            start (tuple[int, int]): Current rider position.
            stops (list[tuple]): Stops as ``(x, y, event, order_id)``.
            occupied (iterable[tuple[int, int]] | None): Positions used by
                other riders. Corner points are chosen to avoid them.

        Returns:
            list[tuple]: Waypoints ``(x, y, event, order_id)``.
        """
        occupied_set = set(occupied or ())
        route = []
        current = (int(start[0]), int(start[1]))
        for stop_x, stop_y, event, order_id in stops:
            target = (int(stop_x), int(stop_y))
            if not self.is_straight(current, target):
                corner = self._choose_corner(current, target, occupied_set)
                route.append((corner[0], corner[1], None, None))
            route.append((target[0], target[1], event, order_id))
            current = target
        logger.debug("Planned route from %s with %d waypoints", start, len(route))
        return route

    def _choose_corner(self, current, target, occupied):
        """Pick the right-angle corner used to reach a non-aligned target.

        Args:
            current (tuple[int, int]): Start point.
            target (tuple[int, int]): Target point.
            occupied (set[tuple[int, int]]): Positions to avoid when possible.

        Returns:
            tuple[int, int]: Corner point on the street grid.
        """
        horizontal_first = (target[0], current[1])
        vertical_first = (current[0], target[1])
        if (self.prefer_streets and horizontal_first in occupied
                and vertical_first not in occupied):
            return vertical_first
        return horizontal_first

    @staticmethod
    def route_length(start, route):
        """Return the total Manhattan length of a route.

        Args:
            start (tuple[int, int]): Starting point.
            route (list[tuple]): Waypoints from :meth:`plan_stops`.

        Returns:
            int: Total length in map units.
        """
        total = 0
        current = (start[0], start[1])
        for point in route:
            nxt = (point[0], point[1])
            total += manhattan(current, nxt)
            current = nxt
        return total

    @staticmethod
    def route_points(start, route):
        """Return the list of (x, y) points for a route including the start.

        Args:
            start (tuple[int, int]): Starting point.
            route (list[tuple]): Waypoints from :meth:`plan_stops`.

        Returns:
            list[tuple[int, int]]: Ordered points.
        """
        return [(start[0], start[1])] + [(point[0], point[1]) for point in route]
