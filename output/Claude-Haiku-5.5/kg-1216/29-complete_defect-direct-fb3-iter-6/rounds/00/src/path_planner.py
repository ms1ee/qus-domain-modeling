"""Grid-based path planning for the 8x8 street grid.

The map is 800x800 units divided into 8x8 blocks of 100x100 units. Streets
run along every grid line (x or y is a multiple of 100). Riders travel only
along streets, moving in 50-unit lattice steps. Cell centres (``n*100+50``)
are off-street points; they are allowed only as route endpoints, which models
the final approach into a restaurant or customer building.

Special cases handled:
    * Start or goal located off-street (cell centres) are connected to the
      four surrounding street points.
    * Start positions that are not on the lattice are snapped to the nearest
      lattice point, with the true start kept as the first waypoint.
    * Straight-line movement (rider directly above/below/left/right of the
      target) is produced naturally by the search when a street connects them.

Conflict handling: riders never block one another, so shared street points
are allowed and a circular wait (deadlock) cannot form.
"""

from __future__ import annotations

import logging
from collections import deque
from functools import lru_cache

from order_model import MAP_SIZE, CELL_SIZE

logger = logging.getLogger(__name__)

LATTICE_STEP = 50
DIRECTIONS = (
    (LATTICE_STEP, 0),
    (-LATTICE_STEP, 0),
    (0, LATTICE_STEP),
    (0, -LATTICE_STEP),
)

Point = tuple[int, int]


def is_lattice_point(point: Point) -> bool:
    """Return True if the point lies on the 50-unit lattice inside the map."""
    x, y = point
    return (
        0 <= x <= MAP_SIZE
        and 0 <= y <= MAP_SIZE
        and x % LATTICE_STEP == 0
        and y % LATTICE_STEP == 0
    )


def is_street_point(point: Point) -> bool:
    """Return True if the point lies on a street (x or y on a grid line)."""
    x, y = point
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_intersection(point: Point) -> bool:
    """Return True if the point is a street intersection."""
    x, y = point
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0


def snap_to_lattice(point: Point) -> Point:
    """Snap a point to the nearest 50-unit lattice point inside the map.

    Args:
        point: Arbitrary integer point within the map.

    Returns:
        The nearest lattice point.
    """
    x, y = point
    sx = min(max(((x + LATTICE_STEP // 2) // LATTICE_STEP) * LATTICE_STEP, 0), MAP_SIZE)
    sy = min(max(((y + LATTICE_STEP // 2) // LATTICE_STEP) * LATTICE_STEP, 0), MAP_SIZE)
    return (sx, sy)


def is_street_edge(a: Point, b: Point) -> bool:
    """Return True if the lattice edge between two neighbours lies on a street.

    A horizontal edge is on a street when its y coordinate is a grid line;
    a vertical edge is on a street when its x coordinate is a grid line.
    """
    if a[1] == b[1]:
        return a[1] % CELL_SIZE == 0
    if a[0] == b[0]:
        return a[0] % CELL_SIZE == 0
    return False


def _in_bounds(point: Point) -> bool:
    """Return True if the point is a lattice point within the map."""
    return is_lattice_point(point)


@lru_cache(maxsize=8192)
def _search(start: Point, goal: Point) -> tuple[Point, ...]:
    """Breadth-first search for a shortest street route between lattice points.

    Args:
        start: Lattice start point.
        goal: Lattice goal point.

    Returns:
        Tuple of lattice waypoints from ``start`` to ``goal`` inclusive, or an
        empty tuple if no route exists.
    """
    if start == goal:
        return (start,)
    endpoints = {start, goal}
    previous: dict[Point, Point | None] = {start: None}
    queue: deque[Point] = deque([start])
    while queue:
        current = queue.popleft()
        if current == goal:
            break
        for dx, dy in DIRECTIONS:
            nxt = (current[0] + dx, current[1] + dy)
            if nxt in previous or not _in_bounds(nxt):
                continue
            allowed = (
                is_street_edge(current, nxt)
                or current in endpoints
                or nxt in endpoints
            )
            if not allowed:
                continue
            previous[nxt] = current
            queue.append(nxt)
    if goal not in previous:
        return ()
    route: list[Point] = []
    node: Point | None = goal
    while node is not None:
        route.append(node)
        node = previous[node]
    route.reverse()
    return tuple(route)


class PathPlanner:
    """Plans rider routes over the street grid.

    Usage::

        planner = PathPlanner()
        waypoints = planner.plan((0, 0), (50, 50))
    """

    def plan(self, start: Point, goal: Point) -> list[Point]:
        """Compute a street-following waypoint list from ``start`` to ``goal``.

        Args:
            start: Current rider position ``(x, y)``.
            goal: Target position ``(x, y)`` (usually a cell centre).

        Returns:
            Ordered list of waypoints; the first element is ``start`` and the
            last is ``goal``. A single-element list means no movement needed.

        Raises:
            ValueError: If a point is malformed or outside the map.
            RuntimeError: If no route can be found (should not happen).
        """
        start = self._coerce(start, "start")
        goal = self._coerce(goal, "goal")
        lat_start = snap_to_lattice(start)
        lat_goal = snap_to_lattice(goal)
        route = _search(lat_start, lat_goal)
        if not route:
            raise RuntimeError(f"No route found from {start} to {goal}")
        path = list(route)
        if start != lat_start:
            path.insert(0, start)
        if goal != lat_goal:
            path.append(goal)
        return path

    @staticmethod
    def is_special_case(start: Point, goal: Point) -> bool:
        """Return True when the route starts or ends off-street.

        Such routes use the special approach into a cell centre.
        """
        return not is_street_point(start) or not is_street_point(goal)

    @staticmethod
    def path_length(path: list[Point]) -> int:
        """Return the total Manhattan length of a waypoint list."""
        total = 0
        for a, b in zip(path, path[1:]):
            total += abs(a[0] - b[0]) + abs(a[1] - b[1])
        return total

    @staticmethod
    def _coerce(point: Point, label: str) -> Point:
        """Validate and normalise a point.

        Raises:
            ValueError: If the point is malformed or outside the map.
        """
        if len(point) != 2:
            raise ValueError(f"{label} must have 2 coordinates")
        x, y = int(point[0]), int(point[1])
        if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
            raise ValueError(f"{label} {(x, y)} is outside the 0-{MAP_SIZE} map")
        return (x, y)
