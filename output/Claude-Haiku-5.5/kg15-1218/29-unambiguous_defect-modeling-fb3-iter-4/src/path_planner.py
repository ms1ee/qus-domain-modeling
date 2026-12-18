"""Grid-based path planning that prioritises streets.

Movement is restricted to the 50-unit lattice. Street points are traversable,
restaurant/customer cell centres may only be used as the start or the goal of
a leg, so a route never shortcuts through a block interior.

Special cases handled here:
    * Directly above/below (same column) or left/right (same row) a street
      line: the rider moves in a straight line without searching.
    * Off-lattice starts (a rider placed between two lattice points on a
      street): the route first steps to the nearest lattice point on that
      street.
    * Multi-destination routes: legs are chained so that a rider goes from its
      position to the restaurant and then to the customer.

Path conflicts are not blocked; riders may share street points, which keeps
the planner deadlock-free.
"""

from __future__ import annotations

from collections import deque
from typing import Iterator, Optional, Sequence

from grid_map import (CELL_SIZE, LATTICE_STEP, GridMap, Point, is_location,
                      is_valid_point, manhattan)

_DIRECTIONS = ((LATTICE_STEP, 0), (-LATTICE_STEP, 0),
               (0, LATTICE_STEP), (0, -LATTICE_STEP))


class PathPlanner:
    """Plan routes along streets on the 8x8 grid."""

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create a planner.

        Args:
            grid_map: Map description; a default 800x800 map is used if None.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()

    @staticmethod
    def is_directly_above_or_below(a: Point, b: Point) -> bool:
        """Return True if ``b`` lies directly above or below ``a``."""
        return a[0] == b[0]

    @staticmethod
    def _neighbors(point: Point) -> Iterator[Point]:
        """Yield the valid lattice neighbours of ``point``."""
        x, y = point
        for dx, dy in _DIRECTIONS:
            nx, ny = x + dx, y + dy
            if is_valid_point(nx, ny):
                yield nx, ny

    def plan(self, start: Point, goal: Point) -> Optional[list[Point]]:
        """Compute a street route from ``start`` to ``goal``.

        Args:
            start: Current lattice position.
            goal: Target lattice position.

        Returns:
            The list of points visited after ``start`` up to and including
            ``goal``. An empty list if already there, or None if unreachable.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if not is_valid_point(*start) or not is_valid_point(*goal):
            return None
        # Special case: straight run along a street line.
        if start[0] == goal[0] and start[0] % CELL_SIZE == 0:
            return self._straight(start, goal, axis=1)
        if start[1] == goal[1] and start[1] % CELL_SIZE == 0:
            return self._straight(start, goal, axis=0)
        return self._bfs(start, goal)

    def plan_from(self, start: Point,
                  goal: Point) -> Optional[list[Point]]:
        """Like :meth:`plan`, but accepts an off-lattice start position.

        If ``start`` lies between lattice points on a street, the returned
        route begins with the nearest reachable lattice point on that street.

        Returns:
            Points to visit after ``start`` (the first one may be a lattice
            entry point), an empty list if already at ``goal``, or None.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if is_valid_point(*start):
            return self.plan(start, goal)
        best: Optional[tuple[int, list[Point]]] = None
        for candidate in self._entry_candidates(start):
            leg = self.plan(candidate, goal)
            if leg is None:
                continue
            cost = manhattan(start, candidate) + LATTICE_STEP * len(leg)
            if best is None or cost < best[0]:
                best = (cost, [candidate] + leg)
        return None if best is None else best[1]

    def plan_route(self, start: Point,
                   stops: Sequence[Point]) -> Optional[list[Point]]:
        """Chain legs through ``stops`` in order (multi-destination route).

        Args:
            start: Starting lattice position.
            stops: Ordered destinations, e.g. [restaurant, customer].

        Returns:
            Concatenated points after ``start`` or None if any leg fails.
        """
        route: list[Point] = []
        current = start
        for stop in stops:
            leg = self.plan(current, stop)
            if leg is None:
                return None
            route.extend(leg)
            current = stop
        return route

    @staticmethod
    def _entry_candidates(start: Point) -> list[Point]:
        """Lattice points reachable from an off-lattice ``start``.

        Prefers the two lattice points on the street the start lies on. Falls
        back to the four surrounding lattice corners if no street applies.
        """
        x, y = start
        lo_x = x - x % LATTICE_STEP
        hi_x = lo_x + LATTICE_STEP
        lo_y = y - y % LATTICE_STEP
        hi_y = lo_y + LATTICE_STEP
        if y % CELL_SIZE == 0:
            points = [(lo_x, y), (hi_x, y)]
        elif x % CELL_SIZE == 0:
            points = [(x, lo_y), (x, hi_y)]
        else:
            points = [(lo_x, lo_y), (hi_x, lo_y), (lo_x, hi_y), (hi_x, hi_y)]
        return [p for p in points if is_valid_point(*p) and p != start]

    @staticmethod
    def _straight(start: Point, goal: Point, axis: int) -> list[Point]:
        """Return a straight run along ``axis`` (0 = x changes, 1 = y)."""
        step = LATTICE_STEP if goal[axis] > start[axis] else -LATTICE_STEP
        path: list[Point] = []
        if axis == 1:
            for y in range(start[1] + step, goal[1] + step, step):
                path.append((start[0], y))
        else:
            for x in range(start[0] + step, goal[0] + step, step):
                path.append((x, start[1]))
        return path

    def _bfs(self, start: Point, goal: Point) -> Optional[list[Point]]:
        """Breadth-first search over street points.

        Location centres are not expanded unless they are the start point, so
        they cannot be used as transit points.
        """
        came: dict[Point, Optional[Point]] = {start: None}
        queue: deque[Point] = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            if current != start and is_location(*current):
                continue
            for nxt in self._neighbors(current):
                if nxt not in came:
                    came[nxt] = current
                    queue.append(nxt)
        if goal not in came:
            return None
        path: list[Point] = []
        node: Optional[Point] = goal
        while node is not None and node != start:
            path.append(node)
            node = came[node]
        path.reverse()
        return path
