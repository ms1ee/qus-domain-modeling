"""Grid-based path planning for riders.

The planner searches the 9x9 street-intersection graph. Movement is only
allowed along streets (axis-aligned, one grid cell at a time). The search
minimises travel cost where each step costs ``MOVE_COST`` and each right-angle
turn adds ``TURN_COST``, so the planner prefers straight streets and few turns.
Special cases handled:

* Target directly above/below (or beside) the start: a straight route is used
  whenever it is not obstructed.
* Obstructed routes: nodes in ``blocked`` are avoided; if no route exists the
  planner falls back to an unobstructed route.
"""

import heapq
from typing import Dict, Iterable, List, Optional, Set, Tuple

from grid import CELL_SIZE, MAP_SIZE, Point, is_intersection

DIRECTIONS: Tuple[Point, ...] = ((1, 0), (-1, 0), (0, 1), (0, -1))
NO_DIRECTION = -1


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Plans axis-aligned routes over the street grid.

    Attributes:
        MOVE_COST: Cost of moving one street segment.
        TURN_COST: Additional cost of changing direction.
    """

    MOVE_COST = 10
    TURN_COST = 3

    def plan(self, start: Point, goal: Point,
             blocked: Optional[Iterable[Point]] = None) -> List[Point]:
        """Compute a street route from ``start`` to ``goal``.

        Args:
            start: Starting street intersection.
            goal: Destination street intersection.
            blocked: Optional intersections to avoid (start and goal are
                always allowed).

        Returns:
            Ordered list of intersections including both ``start`` and
            ``goal``. A single-element list is returned when they coincide.

        Raises:
            ValueError: If either point is not a street intersection or no
                route exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        for point in (start, goal):
            if not is_intersection(*point):
                raise ValueError(f"{point} is not a street intersection")
        if start == goal:
            return [start]

        avoid: Set[Point] = set(blocked or ())
        avoid.discard(start)
        avoid.discard(goal)

        if start[0] == goal[0] or start[1] == goal[1]:
            straight = self._straight_route(start, goal, avoid)
            if straight is not None:
                return straight

        route = self._search(start, goal, avoid)
        if route is None and avoid:
            route = self._search(start, goal, set())
        if route is None:
            raise ValueError(f"no route from {start} to {goal}")
        return route

    def _straight_route(self, start: Point, goal: Point,
                        blocked: Set[Point]) -> Optional[List[Point]]:
        """Special case: walk straight along a street if it is unobstructed.

        Returns:
            The straight route, or None if it is obstructed.
        """
        step_x = _sign(goal[0] - start[0]) * CELL_SIZE
        step_y = _sign(goal[1] - start[1]) * CELL_SIZE
        route = [start]
        current = start
        while current != goal:
            current = (current[0] + step_x, current[1] + step_y)
            if current != goal and current in blocked:
                return None
            route.append(current)
        return route

    def _search(self, start: Point, goal: Point,
                blocked: Set[Point]) -> Optional[List[Point]]:
        """Dijkstra search over (intersection, incoming direction) states."""
        start_state = (start, NO_DIRECTION)
        best: Dict[Tuple[Point, int], float] = {start_state: 0}
        parent: Dict[Tuple[Point, int], Tuple[Point, int]] = {}
        heap = [(0, start, NO_DIRECTION)]

        while heap:
            cost, node, direction = heapq.heappop(heap)
            state = (node, direction)
            if cost > best.get(state, float("inf")):
                continue
            if node == goal:
                return self._rebuild(state, parent, start_state)
            for new_dir, (dx, dy) in enumerate(DIRECTIONS):
                nxt = (node[0] + dx * CELL_SIZE, node[1] + dy * CELL_SIZE)
                if not (0 <= nxt[0] <= MAP_SIZE and 0 <= nxt[1] <= MAP_SIZE):
                    continue
                if nxt in blocked:
                    continue
                step = self.MOVE_COST
                if direction != NO_DIRECTION and direction != new_dir:
                    step += self.TURN_COST
                new_state = (nxt, new_dir)
                new_cost = cost + step
                if new_cost < best.get(new_state, float("inf")):
                    best[new_state] = new_cost
                    parent[new_state] = state
                    heapq.heappush(heap, (new_cost, nxt, new_dir))
        return None

    @staticmethod
    def _rebuild(state, parent, start_state) -> List[Point]:
        """Reconstruct the node list from the parent map."""
        route: List[Point] = []
        current = state
        while True:
            route.append(current[0])
            if current == start_state:
                break
            current = parent[current]
        route.reverse()
        return route
