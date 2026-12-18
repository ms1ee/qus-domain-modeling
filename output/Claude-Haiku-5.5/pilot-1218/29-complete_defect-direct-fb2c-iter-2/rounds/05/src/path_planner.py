"""Grid-based path planning for the 8x8 street network.

The city is an 800x800 unit map divided into 8x8 cells of 100x100 units.
Streets are the grid lines where ``x`` or ``y`` is a multiple of 100.
Restaurants and customers sit at cell centres (``x % 100 == 50``).
Riders may only travel along streets; the final approach from a street
into a cell centre is the single allowed "special" entry move.

Routes start from the rider's actual position. If that position is off
the street network (e.g. inside a block), several short approach legs to
the neighbouring streets are evaluated and the one giving the shortest
total street route is used. The remainder is found with breadth-first
search on a 50-unit lattice, which yields shortest street-following paths
with right-angle turns.
"""

import logging
from collections import deque
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

import system

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


class PathPlanner:
    """Compute street-following routes and advance riders along them."""

    def __init__(self, map_size: int = system.MAP_SIZE,
                 cell_size: int = system.CELL_SIZE) -> None:
        """Create a planner.

        Args:
            map_size: Side length of the square map in units.
            cell_size: Side length of one grid cell in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.step = cell_size // 2

    # ----- geometry helpers --------------------------------------------------
    @staticmethod
    def is_center(point: Point) -> bool:
        """Return True if ``point`` is a grid cell centre (a building)."""
        return point[0] % 100 == 50 and point[1] % 100 == 50

    def is_street(self, point: Point) -> bool:
        """Return True if ``point`` lies on a street grid line."""
        return point[0] % self.cell_size == 0 or point[1] % self.cell_size == 0

    def in_bounds(self, point: Point) -> bool:
        """Return True if ``point`` lies inside the map."""
        return (0 <= point[0] <= self.map_size
                and 0 <= point[1] <= self.map_size)

    @staticmethod
    def _floor_multiple(value: int, multiple: int) -> int:
        """Return the largest multiple of ``multiple`` not above ``value``."""
        return (value // multiple) * multiple

    @staticmethod
    def _ceil_multiple(value: int, multiple: int) -> int:
        """Return the smallest multiple of ``multiple`` not below ``value``."""
        floor = (value // multiple) * multiple
        return floor if floor == value else floor + multiple

    @staticmethod
    def _nearest_multiple(value: int, multiple: int) -> int:
        """Return the multiple of ``multiple`` closest to ``value``."""
        low = (value // multiple) * multiple
        high = low + multiple
        return low if value - low <= high - value else high

    @staticmethod
    def is_aligned(start: Point, goal: Point) -> bool:
        """Return True if ``start`` is directly above/below/left/right of goal.

        Used as a special case flag: the rider approaches the target along
        a single straight street.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def path_length(start: Point, route: Sequence[Point]) -> int:
        """Return the total Manhattan length of ``route`` starting at ``start``."""
        total = 0
        current = start
        for point in route:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total

    # ----- search ------------------------------------------------------------
    def _neighbors(self, node: Point, goal: Point) -> Iterator[Point]:
        """Yield legal successors of ``node``.

        Movement rules:
        * Streets only: a move must lie on a street line.
        * A cell centre can be left only through its adjacent street point
          (the entry/exit special case); centres are never passed through.
        * The goal centre may be entered from an adjacent street point.
        """
        node_is_center = self.is_center(node)
        s = self.step
        for dx, dy in ((s, 0), (-s, 0), (0, s), (0, -s)):
            nxt = (node[0] + dx, node[1] + dy)
            if not self.in_bounds(nxt):
                continue
            if nxt == goal:
                yield nxt
                continue
            if self.is_center(nxt) or not self.is_street(nxt):
                continue
            if not node_is_center:
                # Horizontal moves need a horizontal street (y on a grid line)
                if dx != 0 and node[1] % self.cell_size != 0:
                    continue
                # Vertical moves need a vertical street (x on a grid line)
                if dy != 0 and node[0] % self.cell_size != 0:
                    continue
            yield nxt

    def _search(self, start: Point, goal: Point) -> List[Point]:
        """Breadth-first search on the street lattice.

        Returns:
            Lattice points after ``start`` up to and including ``goal``.
            Falls back to a direct move if no street route exists.
        """
        if start == goal:
            return []
        previous: Dict[Point, Optional[Point]] = {start: None}
        queue: deque = deque([start])
        while queue:
            node = queue.popleft()
            if node == goal:
                break
            for nxt in self._neighbors(node, goal):
                if nxt not in previous:
                    previous[nxt] = node
                    queue.append(nxt)

        if goal not in previous:
            logger.warning("No street route from %s to %s; using direct move",
                           start, goal)
            return [goal]

        path: List[Point] = []
        node: Optional[Point] = goal
        while node is not None and node != start:
            path.append(node)
            node = previous[node]
        path.reverse()
        return path

    def _approach_candidates(self, start: Point) -> List[Tuple[List[Point], Point]]:
        """List the ways to get from ``start`` onto the street lattice.

        Returns:
            List of (leg waypoints, lattice anchor) tuples. A start that is
            already a lattice point or a cell centre yields a single empty
            leg anchored at the start itself.
        """
        if self.is_center(start):
            return [([], start)]
        x, y = start
        s = self.step
        cs = self.cell_size
        if x % s == 0 and y % s == 0:
            return [([], start)]

        candidates: List[Tuple[List[Point], Point]] = []

        def add(points: List[Point], anchor: Point) -> None:
            leg: List[Point] = []
            for point in points:
                if point != start and (not leg or leg[-1] != point):
                    leg.append(point)
            candidate = (leg, anchor)
            if candidate not in candidates:
                candidates.append(candidate)

        if self.is_street(start):
            # On a street: slide along it to either neighbouring lattice point.
            if x % cs == 0:
                for ly in {self._floor_multiple(y, s), self._ceil_multiple(y, s)}:
                    add([(x, ly)], (x, ly))
            else:
                for lx in {self._floor_multiple(x, s), self._ceil_multiple(x, s)}:
                    add([(lx, y)], (lx, y))
            return candidates

        # Inside a block: reach either neighbouring vertical or horizontal
        # street, then move along it to the nearest lattice point.
        for street_x in {self._floor_multiple(x, cs), self._ceil_multiple(x, cs)}:
            anchor_y = self._nearest_multiple(y, s)
            add([(street_x, y), (street_x, anchor_y)], (street_x, anchor_y))
        for street_y in {self._floor_multiple(y, cs), self._ceil_multiple(y, cs)}:
            anchor_x = self._nearest_multiple(x, s)
            add([(x, street_y), (anchor_x, street_y)], (anchor_x, street_y))
        return candidates

    def snap(self, point: Point) -> Point:
        """Snap an arbitrary point down to the 50-unit lattice."""
        return (int(point[0]) // self.step * self.step,
                int(point[1]) // self.step * self.step)

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Compute the shortest street-following route from ``start`` to ``goal``.

        Args:
            start: Current position of the rider.
            goal: Target point (a cell centre).

        Returns:
            Ordered list of waypoints after ``start`` ending at ``goal``.
            An empty list means the rider is already at the goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []

        best: List[Point] = []
        best_cost: Optional[int] = None
        for leg, anchor in self._approach_candidates(start):
            if anchor == goal:
                route = leg
            else:
                route = leg + self._search(anchor, goal)
            cost = self.path_length(start, route)
            if best_cost is None or cost < best_cost:
                best, best_cost = route, cost
        return best

    # ----- movement ----------------------------------------------------------
    def advance(self, position: Point, route: Sequence[Point],
                speed: int) -> Tuple[Point, List[Point], int]:
        """Move up to ``speed`` units along ``route``.

        Args:
            position: Current (x, y) position.
            route: Remaining waypoints to visit.
            speed: Maximum distance travelled in this tick.

        Returns:
            Tuple of (new position, remaining route, distance moved).
        """
        x, y = int(position[0]), int(position[1])
        remaining = int(speed)
        pending = list(route)
        moved_total = 0
        while remaining > 0 and pending:
            tx, ty = pending[0]
            dist = abs(tx - x) + abs(ty - y)
            if dist <= remaining:
                x, y = tx, ty
                remaining -= dist
                moved_total += dist
                pending.pop(0)
                continue
            # Partial move towards the next waypoint (x first, then y).
            step_x = min(abs(tx - x), remaining)
            if step_x:
                x += step_x if tx > x else -step_x
            remaining -= step_x
            step_y = min(abs(ty - y), remaining)
            if step_y:
                y += step_y if ty > y else -step_y
            remaining -= step_y
            moved_total += step_x + step_y
            break
        return (x, y), pending, moved_total
