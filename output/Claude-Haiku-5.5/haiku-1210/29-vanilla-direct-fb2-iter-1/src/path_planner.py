"""Grid-based path planning for riders on the 8x8 street grid.

Streets are the grid lines where x or y is a multiple of 100. Riders travel
along streets for the bulk of a trip:

1. If the rider is inside a cell, it first makes a short perpendicular
   "special case" move onto the nearest street lying on the side of the
   destination (so the first movement always heads toward the destination).
   If no such street exists, the rider approaches directly.
2. It then follows a shortest path through the street network (breadth-first
   search over street points only) to the street point that best serves the
   destination.
3. If the destination lies inside a cell, the last few units are a straight
   approach from that street point into the destination.

Every step is a single unit move, so per-tick movement is exact. Riders may
share positions; no blocking occurs, so deadlock is impossible.
"""

from __future__ import annotations

import math
from collections import deque
from typing import Iterable

from constants import CELL_SIZE, MAP_SIZE

Point = tuple[int, int]


class PathPlanner:
    """Stateless helper that computes rider routes along the street grid."""

    @staticmethod
    def on_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street grid line.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when x or y is a multiple of the cell size.
        """
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def street_distance(x: int, y: int) -> int:
        """Return the distance from a point to the nearest street line.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Smallest distance to any horizontal or vertical street.
        """

        def offset(value: int) -> int:
            remainder = value % CELL_SIZE
            return min(remainder, CELL_SIZE - remainder)

        return min(offset(x), offset(y))

    @classmethod
    def is_special_location(cls, x: int, y: int) -> bool:
        """Return True if the point is off the street grid (special case).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when the point lies inside a cell rather than on a street.
        """
        return not cls.on_street(x, y)

    @staticmethod
    def nearest_street_point(x: int, y: int) -> Point:
        """Return the closest point on a street, moving along one axis only.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            The street point reached by the shorter axis-aligned move.
        """
        lx = min(max(round(x / CELL_SIZE) * CELL_SIZE, 0), MAP_SIZE)
        ly = min(max(round(y / CELL_SIZE) * CELL_SIZE, 0), MAP_SIZE)
        if abs(y - ly) <= abs(x - lx):
            return (x, ly)
        return (lx, y)

    @staticmethod
    def toward_street_point(cur: Point, goal: Point) -> Point | None:
        """Return the nearest street point reached by moving toward the goal.

        Only streets lying between the current point and the goal (on one
        axis) are considered, so the move never goes away from the goal.

        Args:
            cur: Current off-street position.
            goal: Destination position.

        Returns:
            The chosen street point, or None if no such street exists.
        """
        x, y = cur
        gx, gy = goal
        options: list[tuple[int, Point]] = []
        if gy != y:
            if gy > y:
                ly = math.ceil(y / CELL_SIZE) * CELL_SIZE
            else:
                ly = (y // CELL_SIZE) * CELL_SIZE
            if (gy > y and ly <= gy) or (gy < y and ly >= gy):
                options.append((abs(ly - y), (x, ly)))
        if gx != x:
            if gx > x:
                lx = math.ceil(x / CELL_SIZE) * CELL_SIZE
            else:
                lx = (x // CELL_SIZE) * CELL_SIZE
            if (gx > x and lx <= gx) or (gx < x and lx >= gx):
                options.append((abs(lx - x), (lx, y)))
        if not options:
            return None
        return min(options)[1]

    @staticmethod
    def _straight(start: Point, goal: Point) -> list[Point]:
        """Return unit steps from start to goal (excluding start, including goal).

        The path is horizontal first, then vertical.
        """
        points: list[Point] = []
        x, y = start
        tx, ty = goal
        while x != tx:
            x += 1 if tx > x else -1
            points.append((x, y))
        while y != ty:
            y += 1 if ty > y else -1
            points.append((x, y))
        return points

    @staticmethod
    def _street_bfs(start: Point) -> dict[Point, Point | None]:
        """Breadth-first search over street points only.

        Args:
            start: A street point.

        Returns:
            Parent map; the start point maps to None.
        """
        parent: dict[Point, Point | None] = {start: None}
        queue: deque[Point] = deque([start])
        while queue:
            x, y = queue.popleft()
            for nxt in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if nxt in parent:
                    continue
                nx, ny = nxt
                if not (0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE):
                    continue
                if not (nx % CELL_SIZE == 0 or ny % CELL_SIZE == 0):
                    continue
                parent[nxt] = (x, y)
                queue.append(nxt)
        return parent

    @staticmethod
    def _walk_back(parent: dict[Point, Point | None], end: Point) -> list[Point]:
        """Return the BFS path ending at ``end``, excluding the root point."""
        path: list[Point] = []
        node = end
        while parent[node] is not None:
            path.append(node)
            node = parent[node]  # type: ignore[assignment]
        path.reverse()
        return path

    @staticmethod
    def access_points(goal: Point) -> list[Point]:
        """Return street points from which a cell-interior goal can be approached.

        Args:
            goal: Destination inside a cell.

        Returns:
            The two vertical street points at the goal's height and the two
            horizontal street points at the goal's column that are in bounds.
        """
        gx, gy = goal
        left = (gx // CELL_SIZE) * CELL_SIZE
        right = left + CELL_SIZE
        bottom = (gy // CELL_SIZE) * CELL_SIZE
        top = bottom + CELL_SIZE
        candidates = [(left, gy), (right, gy), (gx, bottom), (gx, top)]
        return [
            (cx, cy)
            for cx, cy in candidates
            if 0 <= cx <= MAP_SIZE and 0 <= cy <= MAP_SIZE
        ]

    @classmethod
    def route_points(cls, start: Point, goal: Point) -> list[Point]:
        """Compute every unit position from ``start`` to ``goal``.

        Args:
            start: Current position.
            goal: Destination position.

        Returns:
            List of unit points visited after ``start``, ending at ``goal``.
            Empty if start equals goal.
        """
        if start == goal:
            return []

        points: list[Point] = []
        cur = start
        if not cls.on_street(*cur):
            snap = cls.toward_street_point(cur, goal)
            if snap is None:
                # No street lies toward the goal (same cell): approach directly.
                return cls._straight(cur, goal)
            points.extend(cls._straight(cur, snap))
            cur = snap
        if cur == goal:
            return points

        candidates = [goal] if cls.on_street(*goal) else cls.access_points(goal)
        parent = cls._street_bfs(cur)

        best: Point | None = None
        best_cost: int | None = None
        for cand in candidates:
            if cand not in parent:
                continue
            depth = len(cls._walk_back(parent, cand))
            cost = depth + abs(cand[0] - goal[0]) + abs(cand[1] - goal[1])
            if best_cost is None or cost < best_cost:
                best, best_cost = cand, cost

        if best is None:  # pragma: no cover - the street graph is connected
            points.extend(cls._straight(cur, goal))
            return points

        points.extend(cls._walk_back(parent, best))
        points.extend(cls._straight(best, goal))
        return points

    @classmethod
    def next_step(cls, x: int, y: int, tx: int, ty: int) -> Point:
        """Compute the next single-unit position toward a target.

        Kept for compatibility; movement uses :meth:`route_points`.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.

        Returns:
            The new ``(x, y)`` position after one unit of movement.
        """
        if (x, y) == (tx, ty):
            return (x, y)
        candidates: list[Point] = []
        if tx != x:
            candidates.append((x + (1 if tx > x else -1), y))
        if ty != y:
            candidates.append((x, y + (1 if ty > y else -1)))
        if len(candidates) == 1:
            return candidates[0]
        ranked = sorted(
            enumerate(candidates),
            key=lambda item: (
                not cls.on_street(*item[1]),
                cls.street_distance(*item[1]),
                item[0],
            ),
        )
        return ranked[0][1]

    @classmethod
    def advance(
        cls, x: int, y: int, tx: int, ty: int, speed: int
    ) -> tuple[int, int, bool, int]:
        """Move up to ``speed`` greedy unit steps toward a target.

        Kept for compatibility; movement uses :meth:`route_points`.

        Returns:
            A tuple ``(new_x, new_y, arrived, units_moved)``.
        """
        moved = 0
        while moved < speed and (x, y) != (tx, ty):
            x, y = cls.next_step(x, y, tx, ty)
            moved += 1
        return x, y, (x, y) == (tx, ty), moved

    @classmethod
    def plan_route(cls, start: Point, stops: Iterable[Point]) -> list[Point]:
        """Compute every unit position visited while visiting stops in order.

        Multi-destination routes (restaurant then customer for each queued
        order) are followed sequentially without reordering.

        Args:
            start: Starting position.
            stops: Ordered destinations.

        Returns:
            List of visited points, beginning with ``start``.
        """
        points: list[Point] = [start]
        cur = start
        for stop in stops:
            points.extend(cls.route_points(cur, stop))
            cur = stop
        return points

    @staticmethod
    def ticks_for_route(points: list[Point], speed: int) -> int:
        """Estimate the number of ticks needed to traverse a planned route.

        Args:
            points: Route as returned by :meth:`plan_route`.
            speed: Rider speed in units per tick.

        Returns:
            Number of ticks, rounded up.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        steps = max(len(points) - 1, 0)
        return math.ceil(steps / speed) if steps else 0
