"""Grid-based path planning for riders on the 800x800 street map.

Streets are the grid lines where x or y is a multiple of 100. Riders move
only along streets: horizontal moves keep y fixed and vertical moves keep
x fixed. A rider that starts off a street first moves to the nearest street
point. Routes use at most one right-angle turn per leg.

Riders never wait for one another, so the planner has no blocking
mechanism and cannot create deadlocks. Collisions (riders sharing a point)
are detected and reported but do not stop movement.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]


class PathPlanner:
    """Compute street-following waypoints between grid points.

    Attributes:
        map_size: Side length of the square map.
        cell_size: Side length of one grid cell (street spacing).
    """

    def __init__(self, map_size: int = 800, cell_size: int = 100) -> None:
        """Create a planner for the given map geometry.

        Args:
            map_size: Side length of the map in units.
            cell_size: Grid cell size in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size

    def is_on_street(self, point: Point) -> bool:
        """Return True if the point lies on a street inside the map.

        Args:
            point: (x, y) coordinate.
        """
        x, y = point
        if not (0 <= x <= self.map_size and 0 <= y <= self.map_size):
            return False
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_directly_above_or_below(self, start: Point, goal: Point) -> bool:
        """Return True if the goal is in the same column, above or below.

        This is the special case where the rider moves in a straight line
        along a vertical street.

        Args:
            start: Current position.
            goal: Target position.
        """
        return start[0] == goal[0] and start[1] != goal[1]

    def _nearest_street_point(self, point: Point) -> Point:
        """Return the closest street point to an off-street position.

        Args:
            point: Position that is not on a street.

        Returns:
            Nearest point on a horizontal or vertical street.
        """
        x, y = int(point[0]), int(point[1])
        snapped_x = int(round(x / self.cell_size)) * self.cell_size
        snapped_y = int(round(y / self.cell_size)) * self.cell_size
        dist_x = abs(x - snapped_x)
        dist_y = abs(y - snapped_y)
        if dist_y <= dist_x:
            return x, snapped_y
        return snapped_x, y

    def next_waypoint(self, start: Point, goal: Point) -> Point:
        """Return the next point to move toward on a street-following path.

        If the rider is off every street, it first moves to the nearest street
        point. If start and goal share a row or column, the goal is returned
        directly. Otherwise the planner turns at the corner. It moves along
        x first when the rider is on a horizontal street, and along y first
        when the rider is on a vertical street.

        Args:
            start: Current position.
            goal: Target position.

        Returns:
            The next waypoint, which is either the goal or a corner.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        if sx == gx or sy == gy:
            if sx == gx or sy == gy:
                return gx, gy
        on_horizontal = sy % self.cell_size == 0
        on_vertical = sx % self.cell_size == 0
        if not on_horizontal and not on_vertical:
            return self._nearest_street_point((sx, sy))
        if on_horizontal:
            return gx, sy
        return sx, gy

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Return the list of waypoints from start to goal (goal included).

        Args:
            start: Starting position.
            goal: Destination position.

        Returns:
            Ordered list of waypoints. Empty when start equals goal.
        """
        path: List[Point] = []
        current = (int(start[0]), int(start[1]))
        target = (int(goal[0]), int(goal[1]))
        guard = 0
        while current != target and guard < 10:
            nxt = self.next_waypoint(current, target)
            path.append(nxt)
            current = nxt
            guard += 1
        return path

    def plan_route(self, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan a continuous route through several stops in order.

        This supports multi-destination routes such as restaurant then
        customer.

        Args:
            start: Starting position.
            stops: Ordered list of destinations.

        Returns:
            Route points, beginning with start.
        """
        route: List[Point] = [(int(start[0]), int(start[1]))]
        current = route[0]
        for stop in stops:
            for point in self.plan(current, stop):
                route.append(point)
            current = (int(stop[0]), int(stop[1]))
        return route

    @staticmethod
    def route_length(route: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route.

        Args:
            route: Ordered list of points.
        """
        total = 0
        for a, b in zip(route, route[1:]):
            total += abs(a[0] - b[0]) + abs(a[1] - b[1])
        return total

    def optimize_stops(self, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Reorder stops with a nearest-neighbour heuristic.

        Args:
            start: Starting position.
            stops: Unordered destinations.

        Returns:
            Stops in visiting order.
        """
        remaining = list(stops)
        ordered: List[Point] = []
        current = (int(start[0]), int(start[1]))
        while remaining:
            nearest = min(
                remaining,
                key=lambda p: abs(p[0] - current[0]) + abs(p[1] - current[1]),
            )
            ordered.append(nearest)
            remaining.remove(nearest)
            current = nearest
        return ordered

    @staticmethod
    def find_collisions(positions: Sequence[Point]) -> List[Point]:
        """Return the points that are occupied by more than one rider.

        Args:
            positions: Current rider positions.
        """
        seen = set()
        duplicates: List[Point] = []
        for pos in positions:
            key = (int(pos[0]), int(pos[1]))
            if key in seen and key not in duplicates:
                duplicates.append(key)
            seen.add(key)
        return duplicates
