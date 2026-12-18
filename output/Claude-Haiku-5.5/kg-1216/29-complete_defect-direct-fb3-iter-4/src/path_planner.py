"""Grid-based path planning for riders.

Streets are the centre lines of the 8x8 grid cells (x or y equal to
50 + 100k). Riders travel using axis-aligned legs, so every route is
made of horizontal and vertical segments with at most one right-angle
turn per destination.
"""

import logging

import config

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plans Manhattan routes that follow the street grid.

    Route priorities:
        1. Straight-line movement when the target is directly above,
           below, left or right of the start (special case).
        2. Otherwise a single right-angle turn. When the preferred corner
           is occupied, the alternative corner is used to reduce path
           conflicts.

    The start point is used as given (it may be a map origin or any
    abnormal position). Only destinations are snapped to cell centres.
    """

    def __init__(self, cell_size=config.CELL_SIZE, map_size=config.MAP_SIZE,
                 grid_size=config.GRID_SIZE):
        """Create a planner.

        Args:
            cell_size (int): Width of one grid cell in map units.
            map_size (int): Size of the square map in map units.
            grid_size (int): Number of cells per row and column.
        """
        self.cell_size = cell_size
        self.map_size = map_size
        self.grid_size = grid_size
        self.half = cell_size // 2

    def _snap_axis(self, value):
        """Snap a single coordinate to the centre of its cell.

        Args:
            value (int or float): Raw coordinate, possibly out of range.

        Returns:
            int: Cell centre coordinate.
        """
        value = max(0, min(int(value), self.map_size))
        cell = min(value // self.cell_size, self.grid_size - 1)
        return cell * self.cell_size + self.half

    def snap_to_street(self, point):
        """Snap an arbitrary point onto the nearest cell-centre intersection.

        Args:
            point (tuple): (x, y), possibly abnormal.

        Returns:
            tuple: Snapped (x, y).
        """
        return (self._snap_axis(point[0]), self._snap_axis(point[1]))

    def is_on_street(self, point):
        """Check whether a point lies on a street centre line.

        Args:
            point (tuple): (x, y).

        Returns:
            bool: True when x or y lies on a street line.
        """
        return (point[0] % self.cell_size == self.half
                or point[1] % self.cell_size == self.half)

    @staticmethod
    def is_straight(start, goal):
        """Check whether the goal is directly above, below, left or right.

        Args:
            start (tuple): Start (x, y).
            goal (tuple): Goal (x, y).

        Returns:
            bool: True if the two points share an x or y coordinate.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    def plan(self, start, goal, occupied=None):
        """Plan a route from start to goal.

        Args:
            start (tuple): Current position (x, y), used as given.
            goal (tuple): Target position (x, y); snapped to a cell centre.
            occupied (set or None): Intersections currently occupied by
                other riders, used to choose a non-conflicting corner.

        Returns:
            list[tuple]: Waypoints after the start, ending with the goal.
                An empty list means the rider is already at the goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = self.snap_to_street(goal)
        if start == goal:
            return []
        if self.is_straight(start, goal):
            # Special case: target directly above/below (or left/right).
            return [goal]
        horizontal_corner = (goal[0], start[1])
        vertical_corner = (start[0], goal[1])
        corner = horizontal_corner
        if occupied and horizontal_corner in occupied \
                and vertical_corner not in occupied:
            corner = vertical_corner
        return [corner, goal]

    def plan_route(self, start, stops, occupied=None):
        """Plan a continuous route through several stops.

        Args:
            start (tuple): Starting position (x, y).
            stops (list[tuple]): Ordered destinations, e.g. restaurant then
                customer.
            occupied (set or None): Occupied intersections for conflict
                avoidance.

        Returns:
            list[tuple]: Concatenated waypoints for the whole route.
        """
        waypoints = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            legs = self.plan(current, stop, occupied)
            waypoints.extend(legs)
            current = self.snap_to_street(stop)
        return waypoints

    def path_length(self, start, waypoints):
        """Compute the total Manhattan length of a waypoint route.

        Args:
            start (tuple): Starting position.
            waypoints (list[tuple]): Route waypoints.

        Returns:
            int: Total length in map units.
        """
        total = 0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total
