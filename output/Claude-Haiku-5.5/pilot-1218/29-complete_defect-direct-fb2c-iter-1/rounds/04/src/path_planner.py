"""Grid-based path planning for riders.

The city is an 800x800 map with streets on every multiple of 100. Riders
travel only along streets (axis-aligned moves). Route planning:

* Start and goal on the same vertical or horizontal line: direct straight
  movement (special case, "directly above/below" or "beside").
* Otherwise: join the nearest street (the shorter of the two possible
  entries), follow the shortest street path between intersections (BFS),
  then leave the street towards the goal.
* Intersections occupied by other riders are avoided when possible, which
  reduces path conflicts. If no conflict-free route exists the planner falls
  back to the unrestricted route, which prevents deadlocks.
"""

import logging
from collections import deque
from typing import Deque, Dict, Iterable, Iterator, List, Optional, Sequence, Set

from order_model import CELL_SIZE, MAP_SIZE, Point, manhattan

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plan axis-aligned routes on the street grid.

    Attributes:
        map_size: Size of the square map in units.
        street_spacing: Distance between neighbouring street lines.
    """

    def __init__(self, map_size: int = MAP_SIZE, street_spacing: int = CELL_SIZE) -> None:
        """Create a planner.

        Args:
            map_size: Size of the map in units (default 800).
            street_spacing: Spacing between streets (default 100).
        """
        self.map_size = map_size
        self.street_spacing = street_spacing

    def snap_to_street(self, point: Sequence[int]) -> Point:
        """Return the nearest street intersection to ``point``.

        Args:
            point: ``(x, y)`` coordinates.

        Returns:
            Intersection coordinates, clamped to the map.
        """
        return (self._snap_axis(int(point[0])), self._snap_axis(int(point[1])))

    def _snap_axis(self, value: int) -> int:
        half = self.street_spacing // 2
        snapped = ((value + half) // self.street_spacing) * self.street_spacing
        return min(max(snapped, 0), self.map_size)

    def plan(
        self,
        start: Sequence[int],
        goal: Sequence[int],
        occupied: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Compute waypoints from ``start`` to ``goal``.

        Args:
            start: Current position ``(x, y)``.
            goal: Destination ``(x, y)``.
            occupied: Intersections currently occupied by other riders.

        Returns:
            Ordered list of waypoints, excluding ``start`` and ending with
            ``goal``. Empty if the rider is already at the goal.
        """
        start_pt = (int(start[0]), int(start[1]))
        goal_pt = (int(goal[0]), int(goal[1]))
        if start_pt == goal_pt:
            return []

        # Special case: goal directly above/below or beside the rider.
        if start_pt[0] == goal_pt[0] or start_pt[1] == goal_pt[1]:
            return [goal_pt]

        snapped_start = self.snap_to_street(start_pt)
        snapped_goal = self.snap_to_street(goal_pt)
        blocked: Set[Point] = set(occupied) if occupied else set()
        blocked.discard(snapped_start)
        blocked.discard(snapped_goal)

        # Entry onto the street network: the shorter of the two options.
        # Vertical-first reaches a horizontal street; horizontal-first reaches
        # a vertical street. Either way the rider then travels along a street.
        if abs(start_pt[1] - snapped_start[1]) <= abs(start_pt[0] - snapped_start[0]):
            entry = (start_pt[0], snapped_start[1])
        else:
            entry = (snapped_start[0], start_pt[1])

        corridor = self._shortest_street_path(snapped_start, snapped_goal, blocked)
        candidates = (
            [entry]
            + corridor
            + [(goal_pt[0], snapped_goal[1]), goal_pt]
        )
        waypoints = self._compact(start_pt, candidates)
        logger.debug("planned route %s -> %s: %s", start_pt, goal_pt, waypoints)
        return waypoints

    @staticmethod
    def _compact(start: Point, points: Iterable[Point]) -> List[Point]:
        """Remove consecutive duplicate waypoints."""
        result: List[Point] = []
        previous = start
        for point in points:
            if point != previous:
                result.append(point)
                previous = point
        return result

    def _neighbors(self, node: Point) -> Iterator[Point]:
        """Yield street intersections adjacent to ``node``."""
        x, y = node
        step = self.street_spacing
        for nx, ny in ((x + step, y), (x - step, y), (x, y + step), (x, y - step)):
            if 0 <= nx <= self.map_size and 0 <= ny <= self.map_size:
                yield (nx, ny)

    def _shortest_street_path(
        self, src: Point, dst: Point, blocked: Set[Point]
    ) -> List[Point]:
        """Breadth-first search over street intersections.

        Args:
            src: Start intersection.
            dst: Goal intersection.
            blocked: Intersections to avoid (except ``dst``).

        Returns:
            List of intersections from ``src`` to ``dst`` inclusive.
        """
        if src == dst:
            return [src]
        previous: Dict[Point, Optional[Point]] = {src: None}
        queue: Deque[Point] = deque([src])
        while queue:
            node = queue.popleft()
            if node == dst:
                break
            for nxt in self._neighbors(node):
                if nxt in previous:
                    continue
                if nxt in blocked and nxt != dst:
                    continue
                previous[nxt] = node
                queue.append(nxt)

        if dst not in previous:
            if blocked:
                # Conflict avoidance failed; fall back to the free route.
                logger.debug("no conflict-free route, falling back")
                return self._shortest_street_path(src, dst, set())
            return [src, dst]

        path: List[Point] = []
        node: Optional[Point] = dst
        while node is not None:
            path.append(node)
            node = previous[node]
        path.reverse()
        return path

    @staticmethod
    def route_length(start: Sequence[int], waypoints: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route.

        Args:
            start: Starting position.
            waypoints: Ordered waypoints.

        Returns:
            Sum of the Manhattan distances between consecutive points.
        """
        total = 0
        previous = (int(start[0]), int(start[1]))
        for point in waypoints:
            total += manhattan(previous, point)
            previous = point
        return total
