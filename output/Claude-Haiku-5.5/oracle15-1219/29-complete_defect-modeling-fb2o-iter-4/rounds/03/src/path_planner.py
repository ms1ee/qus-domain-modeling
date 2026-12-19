"""Grid-based path planning for rider routes.

Routes are axis-aligned (right-angle turns only). Between two cell centers the
planner evaluates the two possible L-shaped paths and prefers the one that
travels along more street cells and avoids corners occupied by other riders.
A rider directly above/below/beside its target uses a straight-line route.
"""

import logging
import math
from dataclasses import dataclass, field

from grid_map import GridMap

logger = logging.getLogger(__name__)

NON_STREET_PENALTY = 1
OCCUPIED_PENALTY = 1000


@dataclass
class Route:
    """A planned route.

    Attributes:
        waypoints: List of ``(x, y, label)`` tuples. ``label`` is ``"merchant"``
            or ``"customer"`` for stop points, otherwise ``None``.
        distance: Total Manhattan length of the route in units.
        estimated_time: Ticks needed at the planned speed.
        special_case: True if a straight-line special case was used.
    """

    waypoints: list = field(default_factory=list)
    distance: int = 0
    estimated_time: int = 0
    special_case: bool = False


def manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Computes street-preferring routes over the grid map."""

    def __init__(self, grid_map=None):
        """Create a planner.

        Args:
            grid_map: Optional :class:`GridMap`; a default one is built if omitted.
        """
        self.grid = grid_map if grid_map is not None else GridMap()
        self.grid_size = self.grid.width

    def plan_leg(self, start, goal, occupied=frozenset()):
        """Plan a single leg between two cell centers.

        Args:
            start: ``(x, y)`` start point.
            goal: ``(x, y)`` goal point.
            occupied: Set of points that should not be used as corners.

        Returns:
            Tuple ``(points, straight)`` where ``points`` lists the corner (if
            any) and the goal, and ``straight`` is True for the special case of
            a target directly above/below or beside the rider.
        """
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [(gx, gy)], True

        horizontal_corner = (gx, sy)
        vertical_corner = (sx, gy)
        h_cost = self._corner_cost(start, horizontal_corner, goal, occupied)
        v_cost = self._corner_cost(start, vertical_corner, goal, occupied)
        corner = horizontal_corner if h_cost <= v_cost else vertical_corner
        return [corner, (gx, gy)], False

    def plan_route(self, start, stops, occupied=frozenset(), speed=1):
        """Plan a multi-stop route.

        Args:
            start: ``(x, y)`` current position.
            stops: Sequence of ``((x, y), label)`` pairs visited in order.
            occupied: Points to avoid as corners.
            speed: Rider speed used to estimate travel time.

        Returns:
            A :class:`Route`.
        """
        waypoints = []
        distance = 0
        special = False
        current = tuple(start)
        for goal_point, label in stops:
            goal = self.grid.snap(*goal_point)
            points, straight = self.plan_leg(current, goal, occupied)
            special = special or straight
            previous = current
            for index, point in enumerate(points):
                distance += manhattan(previous, point)
                previous = point
                is_last = index == len(points) - 1
                waypoints.append((point[0], point[1], label if is_last else None))
            current = goal
        estimated = math.ceil(distance / speed) if speed > 0 else 0
        route = Route(waypoints=waypoints, distance=distance,
                      estimated_time=estimated, special_case=special)
        logger.debug("Planned route of %d units (%d waypoints)", distance, len(waypoints))
        return route

    def _corner_cost(self, start, corner, goal, occupied):
        """Cost of an L-shaped path through ``corner``."""
        cost = self._segment_cost(start, corner) + self._segment_cost(corner, goal)
        if corner in occupied:
            cost += OCCUPIED_PENALTY
        return cost

    def _segment_cost(self, a, b):
        """Sum of non-street penalties for cells entered along an axis-aligned segment."""
        ax, ay = self.grid.to_grid(*a)
        bx, by = self.grid.to_grid(*b)
        cost = 0
        if ay == by:
            step = 1 if bx >= ax else -1
            for gx in range(ax + step, bx + step, step):
                if not self.grid.is_street(gx, ay):
                    cost += NON_STREET_PENALTY
        elif ax == bx:
            step = 1 if by >= ay else -1
            for gy in range(ay + step, by + step, step):
                if not self.grid.is_street(ax, gy):
                    cost += NON_STREET_PENALTY
        return cost
