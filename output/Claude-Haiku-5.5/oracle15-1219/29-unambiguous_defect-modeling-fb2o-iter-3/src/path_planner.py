"""Grid-based path planning that prioritises travel along streets."""

from typing import Iterable, List, Optional, Sequence

from grid import GridMap, Point


class PathPlanner:
    """Plan axis-aligned routes that stay on the street grid.

    Routes consist of waypoints. Every segment between consecutive waypoints is
    horizontal or vertical and lies on a street once the rider has reached the
    street network, so riders never cut across blocks. Special cases handled:

    * Start inside a grid cell (off-street): a short straight entry leg to the
      nearest street, then street-following movement.
    * Rider on a vertical street, target on the same street ("directly above or
      below") -> straight line.
    * Rider on a horizontal street, target on the same street -> straight line.
    * Rider at an intersection -> one right-angle turn at most.
    """

    def __init__(self, grid: Optional[GridMap] = None) -> None:
        """Create a planner.

        Args:
            grid: Map to plan on; a default :class:`GridMap` is created if omitted.
        """
        self.grid = grid if grid is not None else GridMap()
        self.cell_size = self.grid.cell_size

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan a path from ``start`` to ``goal``.

        Args:
            start: Current position (a street point or a cell centre).
            goal: Destination; must lie on a street (normally an intersection).

        Returns:
            Ordered waypoints excluding ``start`` and ending at ``goal``. An
            empty list means the two points coincide.

        Raises:
            ValueError: If the goal is not on a street.
        """
        if not self.grid.is_road(goal[0], goal[1]):
            raise ValueError(f"goal {goal} is not on a street")
        if tuple(start) == tuple(goal):
            return []
        if not self.grid.is_road(start[0], start[1]):
            entry = self._entry_point(start)
            rest = self._plan_on_road(entry, goal)
            return self._clean(start, [entry] + rest)
        return self._plan_on_road(start, goal)

    def _entry_point(self, start: Point) -> Point:
        """Return the nearest street point reached by one straight leg from ``start``.

        The leg is taken along the axis with the smaller offset to a street line.
        """
        x, y = start
        street_x = self.grid.snap(x)
        street_y = self.grid.snap(y)
        dx = abs(x - street_x)
        dy = abs(y - street_y)
        if dx <= dy:
            return (street_x, y)
        return (x, street_y)

    def _plan_on_road(self, start: Point, goal: Point) -> List[Point]:
        """Plan a street-following path from a point that lies on a street."""
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []

        cs = self.cell_size
        on_vertical = sx % cs == 0 and sy % cs != 0
        on_horizontal = sy % cs == 0 and sx % cs != 0

        if on_vertical:
            # Special case: directly above or below the target on the same street.
            if sx == gx:
                return [(gx, gy)]
            cross_y = self._cross_line(sy, gy)
            return self._clean(start, [(sx, cross_y), (gx, cross_y), (gx, gy)])

        if on_horizontal:
            # Special case: directly left or right of the target on the same street.
            if sy == gy:
                return [(gx, gy)]
            cross_x = self._cross_line(sx, gx)
            return self._clean(start, [(cross_x, sy), (cross_x, gy), (gx, gy)])

        # Standing at an intersection.
        if sx == gx or sy == gy:
            return [(gx, gy)]
        return self._clean(start, [(gx, sy), (gx, gy)])

    def plan_multi(self, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan one continuous route visiting several stops in optimised order.

        Args:
            start: Starting position.
            stops: Destinations to visit.

        Returns:
            Concatenated waypoints for the whole tour.
        """
        waypoints: List[Point] = []
        current = start
        for stop in self.optimize_stops(start, stops):
            waypoints.extend(self.plan(current, stop))
            current = stop
        return waypoints

    def optimize_stops(self, start: Point, stops: Iterable[Point]) -> List[Point]:
        """Order stops with a greedy nearest-neighbour heuristic.

        Args:
            start: Starting position.
            stops: Stops to order.

        Returns:
            The stops in visiting order.
        """
        remaining = list(stops)
        ordered: List[Point] = []
        current = start
        while remaining:
            nxt = min(
                remaining,
                key=lambda p: (abs(p[0] - current[0]) + abs(p[1] - current[1]), p),
            )
            ordered.append(nxt)
            remaining.remove(nxt)
            current = nxt
        return ordered

    @staticmethod
    def path_length(start: Point, waypoints: Sequence[Point]) -> int:
        """Return the total Manhattan length of a waypoint chain.

        Args:
            start: Starting position.
            waypoints: Waypoints returned by :meth:`plan`.

        Returns:
            Total distance in map units.
        """
        total = 0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total

    def distance(self, start: Point, goal: Point) -> int:
        """Return the route distance between two points.

        Args:
            start: Origin point.
            goal: Destination point.

        Returns:
            Distance in map units along the planned route.
        """
        return self.path_length(start, self.plan(start, goal))

    def _cross_line(self, value: int, target: int) -> int:
        """Return the nearest street line on the side of ``value`` facing ``target``.

        Args:
            value: Coordinate that is not a multiple of the cell size.
            target: Target coordinate on the other axis.

        Returns:
            The adjacent street coordinate in the direction of ``target``.
        """
        cs = self.cell_size
        base = value - value % cs
        if target > value:
            return base + cs
        return base

    @staticmethod
    def _clean(start: Point, points: Sequence[Point]) -> List[Point]:
        """Remove consecutive duplicate waypoints."""
        cleaned: List[Point] = []
        current = tuple(start)
        for point in points:
            point = tuple(point)
            if point != current:
                cleaned.append(point)
                current = point
        return cleaned
