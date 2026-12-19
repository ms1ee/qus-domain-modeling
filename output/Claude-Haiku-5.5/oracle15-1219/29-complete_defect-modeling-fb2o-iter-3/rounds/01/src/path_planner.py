"""Grid-based path planning for the 8x8 food delivery map.

The map is an 800x800 coordinate plane divided into an 8x8 grid of
100x100 unit cells. Riders travel along axis-aligned segments only. Each
route is built from L-shaped legs whose first segment runs along the
dominant axis, so movement follows the street-like grid lines. A leg that
is already aligned with the target (directly above, below, left or right)
is a single straight segment.
"""

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"
_SAMPLE_STEP = 10


def to_grid_center(value):
    """Convert a raw 0-800 coordinate to the center of its grid cell.

    Uses ``center = (value // 100) * 100 + 50``. A value of 800 falls on
    the outer boundary and is clamped to the last cell.

    Args:
        value: Integer coordinate in the range 0-800.

    Returns:
        The integer center coordinate of the containing cell.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("coordinate must be an integer")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
    index = min(value // CELL_SIZE, GRID_SIZE - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


class GridMap:
    """Description of the 8x8 cell grid.

    Attributes:
        width: Number of columns.
        height: Number of rows.
        cell_size: Edge length of one cell in coordinate units.
    """

    def __init__(self, width=GRID_SIZE, height=GRID_SIZE, cell_size=CELL_SIZE):
        """Create a grid description.

        Args:
            width: Number of columns.
            height: Number of rows.
            cell_size: Edge length of one cell.
        """
        self.width = width
        self.height = height
        self.cell_size = cell_size

    def cell_of(self, x, y):
        """Return the ``(column, row)`` cell containing a coordinate.

        Out-of-range coordinates are clamped to the nearest border cell.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.

        Returns:
            Tuple ``(col, row)``.
        """
        col = min(max(int(x) // self.cell_size, 0), self.width - 1)
        row = min(max(int(y) // self.cell_size, 0), self.height - 1)
        return col, row

    def center_of(self, col, row):
        """Return the center coordinate of a cell.

        Args:
            col: Column index.
            row: Row index.

        Returns:
            Tuple ``(x, y)`` of the cell center.
        """
        half = self.cell_size // 2
        return col * self.cell_size + half, row * self.cell_size + half

    def contains(self, x, y):
        """Return True if the coordinate lies within the map.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.
        """
        return (0 <= x <= self.width * self.cell_size
                and 0 <= y <= self.height * self.cell_size)


class PathPlanner:
    """Computes grid-following routes between map points.

    Attributes:
        grid_map: GridMap instance the planner operates on.
        grid_size: Number of cells per side.
        cell_size: Edge length of one cell.
    """

    def __init__(self, grid_map=None):
        """Create a planner.

        Args:
            grid_map: Optional GridMap; a default 8x8 map is used otherwise.
        """
        self.grid_map = grid_map or GridMap()
        self.grid_size = self.grid_map.width
        self.cell_size = self.grid_map.cell_size

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two ``(x, y)`` points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def l_path(self, start, goal):
        """Return the waypoints of a right-angle path from start to goal.

        If start and goal share a coordinate the path is a single straight
        segment. Otherwise the leg runs first along the dominant axis
        (the one with the larger distance) and then turns once.

        Args:
            start: Tuple ``(x, y)`` of the starting point.
            goal: Tuple ``(x, y)`` of the destination.

        Returns:
            List of ``(x, y)`` waypoints ending at ``goal``.
        """
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [(gx, gy)]
        if abs(gx - sx) >= abs(gy - sy):
            corner = (gx, sy)
        else:
            corner = (sx, gy)
        return [corner, (gx, gy)]

    def plan_order_route(self, start, restaurant, customer, picked_up=False):
        """Plan the continuous route for one order.

        The route goes from ``start`` to the restaurant (pickup) and then to
        the customer (delivery). If the food is already picked up only the
        delivery leg is planned.

        Args:
            start: Tuple ``(x, y)`` where the rider currently is or will be.
            restaurant: Tuple ``(x, y)`` of the restaurant cell center.
            customer: Tuple ``(x, y)`` of the customer cell center.
            picked_up: True if the food was already collected.

        Returns:
            List of ``(x, y, event)`` waypoints. ``event`` is
            ``EVENT_ARRIVED_MERCHANT`` on the restaurant waypoint,
            ``EVENT_DELIVERED`` on the customer waypoint, otherwise None.
        """
        points = []
        current = (start[0], start[1])
        if not picked_up:
            points.extend(self._leg(current, restaurant, EVENT_ARRIVED_MERCHANT))
            current = (restaurant[0], restaurant[1])
        points.extend(self._leg(current, customer, EVENT_DELIVERED))
        return points

    def _leg(self, start, goal, final_event):
        """Plan one leg and tag its final waypoint with an event."""
        path = self.l_path(start, goal)
        result = [(x, y, None) for x, y in path[:-1]]
        end_x, end_y = path[-1]
        result.append((end_x, end_y, final_event))
        return result

    def route_distance(self, start, points):
        """Return the total Manhattan length of a route.

        Args:
            start: Tuple ``(x, y)`` where the route begins.
            points: Waypoints as returned by ``plan_order_route``.
        """
        total = 0
        prev = (start[0], start[1])
        for point in points:
            target = (point[0], point[1])
            total += self.manhattan(prev, target)
            prev = target
        return total

    def route_cells(self, start, points):
        """Return the set of grid cells a route passes through.

        Args:
            start: Tuple ``(x, y)`` where the route begins.
            points: Waypoints as returned by ``plan_order_route``.

        Returns:
            Set of ``(col, row)`` tuples.
        """
        cells = set()
        prev = (start[0], start[1])
        cells.add(self.grid_map.cell_of(prev[0], prev[1]))
        for point in points:
            target = (point[0], point[1])
            length = self.manhattan(prev, target)
            steps = max(1, length // _SAMPLE_STEP)
            for i in range(1, steps + 1):
                px = prev[0] + (target[0] - prev[0]) * i // steps
                py = prev[1] + (target[1] - prev[1]) * i // steps
                cells.add(self.grid_map.cell_of(px, py))
            prev = target
        return cells
