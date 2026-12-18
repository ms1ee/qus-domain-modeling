"""Grid-based path planning for riders.

The road network consists of the lattice of cell centers (50, 150, ..., 750)
on both axes. Every route is an axis-aligned sequence of adjacent lattice
nodes, so riders always travel along streets with right-angle turns only.
"""

import logging

from globalvar import CELL_SIZE, GRID_DIMENSION, MAP_SIZE

logger = logging.getLogger("dispatch.path")


class PathPlanner:
    """Plans street-following routes on the 8x8 grid.

    Attributes:
        prioritize_streets: If True, routes turn at the corner that keeps the
            first leg horizontal; otherwise the first leg is vertical.
    """

    def __init__(self, prioritize_streets=True):
        """Create a planner.

        Args:
            prioritize_streets: Whether to prefer horizontal-first routing.
        """
        self.prioritize_streets = prioritize_streets

    @staticmethod
    def cell_center(index):
        """Return the center coordinate of the cell with ``index`` on one axis."""
        return index * CELL_SIZE + CELL_SIZE // 2

    @classmethod
    def cell_centers(cls):
        """Return all road nodes (cell centers) of the grid as ``(x, y)`` tuples."""
        return [(cls.cell_center(i), cls.cell_center(j))
                for i in range(GRID_DIMENSION)
                for j in range(GRID_DIMENSION)]

    @staticmethod
    def is_valid_node(point):
        """Return True if ``point`` is a valid road node (a cell center)."""
        x, y = point
        half = CELL_SIZE // 2
        return (0 <= x < MAP_SIZE and 0 <= y < MAP_SIZE
                and x % CELL_SIZE == half and y % CELL_SIZE == half)

    @staticmethod
    def is_special_case(start, goal):
        """Return True if the goal is directly above/below or left/right of start.

        In such cases the rider moves in a single straight line.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def _straight(a, b):
        """Return the nodes from ``a`` (exclusive) to ``b`` (inclusive) on one axis.

        Raises:
            ValueError: If ``a`` and ``b`` are not axis-aligned.
        """
        if a[0] != b[0] and a[1] != b[1]:
            raise ValueError(f"Points {a} and {b} are not axis-aligned.")
        nodes = []
        x, y = a
        while (x, y) != b:
            if x != b[0]:
                x += CELL_SIZE if b[0] > x else -CELL_SIZE
            else:
                y += CELL_SIZE if b[1] > y else -CELL_SIZE
            nodes.append((x, y))
        return nodes

    def plan(self, start, goal):
        """Compute a street-following path from ``start`` to ``goal``.

        Args:
            start: Current road node ``(x, y)``.
            goal: Destination road node ``(x, y)``.

        Returns:
            List of road nodes to visit in order, excluding ``start`` and
            including ``goal``. Empty if already at the goal.

        Raises:
            ValueError: If either point is not a valid road node.
        """
        if not (self.is_valid_node(start) and self.is_valid_node(goal)):
            raise ValueError(f"Invalid road node: start={start}, goal={goal}")
        if start == goal:
            return []
        sx, sy = start
        gx, gy = goal
        corner = (gx, sy) if self.prioritize_streets else (sx, gy)
        return self._straight(start, corner) + self._straight(corner, goal)

    def plan_route(self, start, stops):
        """Plan a continuous route through several destinations in order.

        Args:
            start: Starting road node.
            stops: Ordered list of destination road nodes.

        Returns:
            Concatenated list of road nodes (excluding ``start``).
        """
        route = []
        current = start
        for stop in stops:
            route.extend(self.plan(current, stop))
            current = stop
        return route

    def __repr__(self):
        return f"PathPlanner(prioritize_streets={self.prioritize_streets})"
