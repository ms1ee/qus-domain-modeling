"""Grid-based path planning that prefers streets.

Routes are computed with breadth-first search over street points only.
Two adjacent points are connected only when both lie on a street, which
means every step follows a street (no cutting through cell interiors).
Points that are off the street network (such as cell centres used as
restaurant or customer locations) are attached to the network with a
short straight access segment. Off-network start positions are first
snapped to a nearby street point that minimises the remaining route
length to the goal, so the first moves head toward the destination.
"""

import logging
from collections import deque

import grid

logger = logging.getLogger("dispatch.path")

_STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))


class PathPlanner:
    """Plan street-following routes on the 8x8 grid."""

    def plan(self, start, goal):
        """Compute the list of unit points from ``start`` to ``goal``.

        Args:
            start: (x, y) starting point.
            goal: (x, y) destination point.

        Returns:
            list[tuple[int, int]]: Points visited after ``start`` up to and
            including ``goal``. Empty when start equals goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []

        path = []
        current = start
        if not grid.is_road(*current):
            snap = self._best_snap(current, goal)
            path.extend(self._straight_line(current, snap))
            current = snap

        if grid.is_road(*goal):
            targets = {goal}
        else:
            targets = set(self.access_points(goal))

        leg = self._bfs(current, targets)
        if leg is None:
            logger.warning("No street route from %s to %s; using straight line",
                           current, goal)
            leg = self._straight_line(current, goal)
        path.extend(leg)

        if not grid.is_road(*goal):
            end = path[-1] if path else start
            if end != goal:
                path.extend(self._straight_line(end, goal))
        return path

    def plan_route(self, start, stops):
        """Plan a chained route visiting each stop in order.

        Args:
            start: (x, y) starting point.
            stops: Iterable of (x, y) points visited in order.

        Returns:
            list[tuple[int, int]]: Concatenated unit points of the route.
        """
        points = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            stop = (int(stop[0]), int(stop[1]))
            points.extend(self.plan(current, stop))
            current = stop
        return points

    @staticmethod
    def access_points(point):
        """Return street points adjacent to an off-street cell centre.

        Args:
            point: (x, y) off-street point.

        Returns:
            list[tuple[int, int]]: Neighbouring points that are on a street.
        """
        x, y = point
        half = grid.CELL_HALF
        candidates = [(x - half, y), (x + half, y), (x, y - half), (x, y + half)]
        return [c for c in candidates if grid.is_road(*c)]

    @staticmethod
    def _best_snap(point, goal):
        """Choose the street point that best joins an off-street point to goal.

        Candidates are the nearest street points reachable by a single
        axis-aligned move. The chosen candidate minimises the snap distance
        plus the Manhattan distance from the candidate to the goal, so the
        rider's first moves do not lead away from the destination.

        Args:
            point: Off-street (x, y) point.
            goal: Destination (x, y) point.

        Returns:
            tuple[int, int]: Selected street point.
        """
        x, y = point
        low_x = (x // grid.CELL_SIZE) * grid.CELL_SIZE
        high_x = min(low_x + grid.CELL_SIZE, grid.MAP_SIZE)
        low_y = (y // grid.CELL_SIZE) * grid.CELL_SIZE
        high_y = min(low_y + grid.CELL_SIZE, grid.MAP_SIZE)
        candidates = [(low_x, y), (high_x, y), (x, low_y), (x, high_y)]
        valid = [c for c in candidates if grid.is_road(*c)]

        def total(candidate):
            snap = abs(candidate[0] - x) + abs(candidate[1] - y)
            rest = abs(candidate[0] - goal[0]) + abs(candidate[1] - goal[1])
            return snap + rest

        return min(valid, key=total)

    @staticmethod
    def _straight_line(a, b):
        """Return unit steps from ``a`` to ``b`` moving x first, then y.

        Args:
            a: Start point.
            b: End point.

        Returns:
            list[tuple[int, int]]: Points after ``a`` up to ``b``.
        """
        points = []
        x, y = a
        while x != b[0]:
            x += 1 if b[0] > x else -1
            points.append((x, y))
        while y != b[1]:
            y += 1 if b[1] > y else -1
            points.append((x, y))
        return points

    @staticmethod
    def _bfs(source, targets):
        """Find the shortest street route from ``source`` to any target.

        Args:
            source: Road point to start from.
            targets: Set of acceptable destination road points.

        Returns:
            list[tuple[int, int]] | None: Points after ``source`` up to and
            including the reached target, or None if unreachable.
        """
        if source in targets:
            return []
        parent = {source: None}
        queue = deque([source])
        while queue:
            current = queue.popleft()
            for dx, dy in _STEPS:
                nxt = (current[0] + dx, current[1] + dy)
                if nxt in parent or not grid.is_road(*nxt):
                    continue
                parent[nxt] = current
                if nxt in targets:
                    return _rebuild(parent, nxt)
                queue.append(nxt)
        return None


def _rebuild(parent, end):
    """Reconstruct a path from a BFS parent map.

    Args:
        parent: Dict mapping each visited point to its predecessor.
        end: Final point of the path.

    Returns:
        list[tuple[int, int]]: Points from the first step to ``end``.
    """
    path = []
    node = end
    while parent[node] is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path
