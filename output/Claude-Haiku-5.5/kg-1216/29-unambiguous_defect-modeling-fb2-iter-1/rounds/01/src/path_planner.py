"""Grid-based path planning that prefers streets.

Routes are sequences of axis-aligned waypoints. A rider leaves a cell center
through its southern street, travels along streets, and enters the target
cell from its southern street. Riders directly below or above the target use
a special-case flag so the caller can apply a dedicated movement strategy.
"""

import math

from config import setting
from grid import (
    CELL_HALF,
    CELL_SIZE,
    GridMap,
    is_on_street,
    manhattan,
    nearest_street_column,
    to_cell_center,
)


def _path_length(start, waypoints):
    """Return the total Manhattan length of a polyline."""
    total = 0
    previous = start
    for point in waypoints:
        total += manhattan(previous, point)
        previous = point
    return total


def _dedupe(origin, points):
    """Remove consecutive duplicate points, starting from ``origin``."""
    result = []
    previous = origin
    for point in points:
        if point != previous:
            result.append(point)
            previous = point
    return result


class Route:
    """A planned path for a rider.

    Attributes:
        start: Origin point ``(x, y)``.
        waypoints: Ordered list of points ``(x, y)`` excluding the origin.
        special_case: True when the target is directly above or below the origin.
        total_distance: Total Manhattan length of the path.
        estimated_time: Estimated number of ticks needed at the given speed.
        speed: Speed in units per tick used for the estimate.
    """

    def __init__(self, start, waypoints, speed=1, special_case=False):
        """Create a route.

        Args:
            start: Origin point.
            waypoints: Ordered list of destination points.
            speed: Speed in units per tick.
            special_case: Whether a special movement strategy applies.
        """
        self.start = (int(start[0]), int(start[1]))
        self.waypoints = [(int(x), int(y)) for x, y in waypoints]
        self.special_case = bool(special_case)
        self.speed = max(1, int(speed))
        self.total_distance = _path_length(self.start, self.waypoints)
        self.estimated_time = math.ceil(self.total_distance / self.speed)

    def is_empty(self):
        """Return True when the route has no waypoints."""
        return not self.waypoints

    def points(self):
        """Return the origin followed by all waypoints."""
        return [self.start] + self.waypoints


class PathPlanner:
    """Computes street-following routes on the grid.

    Attributes:
        grid_map: The :class:`GridMap` the planner operates on.
        grid_size: Number of cells per row/column.
        speed: Speed in units per tick used for route time estimates.
    """

    def __init__(self, grid_map=None, speed=None):
        """Create a planner.

        Args:
            grid_map: Optional map description. Defaults to an 800x800 map.
            speed: Optional speed override. Defaults to the configured rider speed.
        """
        self.grid_map = grid_map or GridMap()
        self.grid_size = self.grid_map.grid_dim
        self.speed = int(speed) if speed is not None else int(setting("rider_speed"))

    def plan(self, start, goal):
        """Plan a street-following route from ``start`` to the cell containing ``goal``.

        Args:
            start: Current rider position ``(x, y)``. Must be on a street or at a cell center.
            goal: Destination point; snapped to its cell center.

        Returns:
            A :class:`Route` whose waypoints end at the goal cell center.
        """
        origin = (int(start[0]), int(start[1]))
        goal_cell = to_cell_center(goal[0], goal[1])
        if not is_on_street(*origin):
            origin = to_cell_center(origin[0], origin[1])
        if origin == goal_cell:
            return Route(origin, [], self.speed, False)

        waypoints = []
        current = origin
        if not is_on_street(*current):
            # Leave the cell through its southern street.
            current = (current[0], current[1] - CELL_HALF)
            waypoints.append(current)

        entry_x = goal_cell[0]
        entry_y = goal_cell[1] - CELL_HALF  # Street just below the target cell.

        if current[0] % CELL_SIZE == 0:
            # Riding on a vertical street: go to the target row, then sideways.
            mids = [(current[0], entry_y), (entry_x, entry_y)]
        elif current[1] == entry_y:
            # Already on the target row street.
            mids = [(entry_x, entry_y)]
        else:
            # Riding on a horizontal street: switch to a vertical street near us.
            column = nearest_street_column(entry_x, current[0])
            mids = [(column, current[1]), (column, entry_y), (entry_x, entry_y)]

        waypoints.extend(mids)
        waypoints.append(goal_cell)
        cleaned = _dedupe(origin, waypoints)
        special = origin[0] == goal_cell[0]
        return Route(origin, cleaned, self.speed, special)

    def plan_order(self, start, restaurant, customer):
        """Plan a continuous route: current position → restaurant → customer.

        Args:
            start: Current rider position.
            restaurant: Restaurant point.
            customer: Customer point.

        Returns:
            A :class:`Route` covering both legs.
        """
        first = self.plan(start, restaurant)
        restaurant_cell = to_cell_center(restaurant[0], restaurant[1])
        second = self.plan(restaurant_cell, customer)
        combined = first.waypoints + second.waypoints
        special = first.special_case or second.special_case
        return Route(start, combined, self.speed, special)
