"""Grid-based path planning for riders.

Paths follow the street network (multiples of 100). A path is a list of
axis-aligned waypoints. Locations at cell centers are connected to the street
network through a short access segment.
"""

import logging

import globalvar
from grid import CELL_SIZE, is_lattice, manhattan

logger = logging.getLogger(__name__)


def _dedupe(points):
    """Remove consecutive duplicate points.

    Args:
        points (list[tuple[int, int]]): Input points.

    Returns:
        list[tuple[int, int]]: Points without consecutive duplicates.
    """
    result = []
    for point in points:
        if not result or result[-1] != point:
            result.append(point)
    return result


class PathPlanner:
    """Computes axis-aligned routes that prefer streets.

    Special cases handled:
        * Points on a street snap along that street.
        * Interior cell points (locations) take a short access segment.
        * Corners of L-shaped routes are chosen to avoid congested
          intersections occupied by other moving riders.
        * Multi-stop routes are chained in the order given.
    """

    @staticmethod
    def snap_chain(point):
        """Build the access chain from a point to the nearest street intersection.

        Args:
            point (tuple[int, int]): Start or goal point.

        Returns:
            tuple[list[tuple[int, int]], tuple[int, int]]: The chain (starting
            with ``point``) and the lattice intersection it reaches.
        """
        x, y = point
        if is_lattice(x, y):
            return [point], (x, y)
        if x % CELL_SIZE == 0:
            lattice = (x, (y // CELL_SIZE) * CELL_SIZE)
            return _dedupe([point, lattice]), lattice
        if y % CELL_SIZE == 0:
            lattice = ((x // CELL_SIZE) * CELL_SIZE, y)
            return _dedupe([point, lattice]), lattice
        lx = (x // CELL_SIZE) * CELL_SIZE
        ly = (y // CELL_SIZE) * CELL_SIZE
        return _dedupe([point, (lx, y), (lx, ly)]), (lx, ly)

    @staticmethod
    def path_length(start, waypoints):
        """Total Manhattan length of a waypoint path.

        Args:
            start (tuple[int, int]): Starting point.
            waypoints (list[tuple[int, int]]): Path after the start.

        Returns:
            int: Total travel distance.
        """
        total = 0
        previous = start
        for point in waypoints:
            total += manhattan(previous, point)
            previous = point
        return total

    def _occupancy(self, exclude=None):
        """Collect positions of other riders that are currently moving.

        Args:
            exclude: Rider object to ignore.

        Returns:
            set[tuple[int, int]]: Occupied positions.
        """
        riders = globalvar.get_value("riders") or []
        return {(r.x, r.y) for r in riders if r is not exclude and r.state != 0}

    def _lattice_route(self, a, b, exclude=None):
        """Route between two street intersections using street-aligned legs.

        Args:
            a (tuple[int, int]): Start intersection.
            b (tuple[int, int]): Goal intersection.
            exclude: Rider object to ignore when checking congestion.

        Returns:
            list[tuple[int, int]]: Route from ``a`` to ``b`` inclusive.
        """
        if a == b:
            return [a]
        if a[0] == b[0] or a[1] == b[1]:
            return [a, b]
        horizontal_corner = (b[0], a[1])
        vertical_corner = (a[0], b[1])
        occupied = self._occupancy(exclude)
        if vertical_corner in occupied and horizontal_corner not in occupied:
            return [a, vertical_corner, b]
        return [a, horizontal_corner, b]

    def plan(self, start, goal, exclude=None):
        """Plan a route from ``start`` to ``goal``.

        Args:
            start (tuple[int, int]): Current position.
            goal (tuple[int, int]): Destination position.
            exclude: Rider object ignored during congestion checks.

        Returns:
            list[tuple[int, int]]: Waypoints after ``start``, ending at
            ``goal``. Empty if ``start`` equals ``goal``.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        start_chain, a = self.snap_chain(start)
        goal_chain, b = self.snap_chain(goal)
        route = self._lattice_route(a, b, exclude)
        goal_leg = list(reversed(goal_chain))[1:]
        path = _dedupe(start_chain + route[1:] + goal_leg)
        return path[1:]

    def plan_multi(self, start, stops, exclude=None):
        """Plan a continuous route visiting several stops in order.

        Args:
            start (tuple[int, int]): Current position.
            stops (list[tuple[int, int]]): Ordered stops.
            exclude: Rider object ignored during congestion checks.

        Returns:
            list[tuple[int, int]]: Waypoints after ``start`` for the whole trip.
        """
        waypoints = []
        current = start
        for stop in stops:
            waypoints.extend(self.plan(current, stop, exclude))
            current = stop
        return waypoints
