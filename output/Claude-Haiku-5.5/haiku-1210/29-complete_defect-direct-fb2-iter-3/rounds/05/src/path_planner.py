"""Grid-based path planning on the 8x8 street network.

Every grid cell has an intersection ("node") at its centre. Nodes are
connected by streets (horizontal and vertical segments). Routes follow
streets with at most one right-angle turn per segment: the rider travels
horizontally to the target column first, then vertically to the target
row. This gives a deterministic, street-first path.
"""

import config

CELL = config.CELL_SIZE
CENTER = config.CELL_CENTER_OFFSET
GRID = config.GRID_SIZE


class PathPlanner:
    """Pathfinding logic for the grid street network.

    All coordinates handled by this class are absolute map coordinates
    in the range 0-800. Node coordinates are cell centres such as
    (50, 50), (150, 50), ..., (750, 750).
    """

    @staticmethod
    def _grid_index(value: int) -> int:
        """Return the grid index (0-7) for a map coordinate.

        Args:
            value: Map coordinate in units.

        Returns:
            ``value // 100`` clamped to the valid grid range.
        """
        return min(GRID - 1, max(0, value // CELL))

    @staticmethod
    def _node_coord(index: int) -> int:
        """Return the centre coordinate of a grid index.

        Args:
            index: Grid index 0-7.

        Returns:
            ``index * 100 + 50``.
        """
        return index * CELL + CENTER

    @classmethod
    def snap_to_node(cls, x: int, y: int) -> tuple:
        """Snap a map coordinate to the centre of its grid cell.

        Implements ``center_x = (grid_x // 100) * 100 + 50``, clamping
        values at the map boundary (800) to the last cell.

        Args:
            x: Map x coordinate.
            y: Map y coordinate.

        Returns:
            Tuple ``(center_x, center_y)``.
        """
        return (
            cls._node_coord(cls._grid_index(x)),
            cls._node_coord(cls._grid_index(y)),
        )

    @staticmethod
    def is_node(x: int, y: int) -> bool:
        """Return True if (x, y) lies exactly on a street intersection.

        Args:
            x: Map x coordinate.
            y: Map y coordinate.
        """
        return (x - CENTER) % CELL == 0 and (y - CENTER) % CELL == 0

    @staticmethod
    def manhattan(a: tuple, b: tuple) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point ``(x, y)``.
            b: Second point ``(x, y)``.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_aligned(a: tuple, b: tuple) -> bool:
        """Return True if two points share a row or column.

        A rider aligned with its target moves in a straight line
        (the "directly above or below" special case).

        Args:
            a: First point ``(x, y)``.
            b: Second point ``(x, y)``.
        """
        return a[0] == b[0] or a[1] == b[1]

    @classmethod
    def plan_segment(cls, start: tuple, goal: tuple) -> list:
        """Plan a street-following route between two points.

        The route first moves horizontally to the goal column, then
        vertically to the goal row.

        Args:
            start: Start point ``(x, y)``; snapped to its grid node.
            goal: Goal point ``(x, y)``; snapped to its grid node.

        Returns:
            List of node coordinates from start to goal (inclusive).
            A single-element list is returned when both snap to the
            same node.
        """
        sx, sy = cls._grid_index(start[0]), cls._grid_index(start[1])
        gx, gy = cls._grid_index(goal[0]), cls._grid_index(goal[1])
        cells = [(sx, sy)]
        x, y = sx, sy
        step_x = 1 if gx > x else -1
        while x != gx:
            x += step_x
            cells.append((x, y))
        step_y = 1 if gy > y else -1
        while y != gy:
            y += step_y
            cells.append((x, y))
        return [(cls._node_coord(i), cls._node_coord(j)) for i, j in cells]

    @classmethod
    def plan_route(cls, start: tuple, stops: list) -> tuple:
        """Plan one continuous route through several stops in order.

        This is the multi-destination optimisation: the route
        restaurant -> customer is a single path, and the indices of the
        stops inside that path are returned so that arrival events can be
        fired while the rider travels.

        Args:
            start: Starting point ``(x, y)``.
            stops: Ordered list of destination points ``(x, y)``.

        Returns:
            Tuple ``(path, stop_indices)`` where ``path`` is the list of
            node coordinates (starting at the snapped start node) and
            ``stop_indices[i]`` is the index in ``path`` of stop ``i``.

        Raises:
            ValueError: If ``stops`` is empty.
        """
        if not stops:
            raise ValueError("at least one stop is required")
        current = cls.snap_to_node(start[0], start[1])
        path = [current]
        indices = []
        for stop in stops:
            target = cls.snap_to_node(stop[0], stop[1])
            segment = cls.plan_segment(current, target)
            if len(segment) > 1:
                path.extend(segment[1:])
            else:
                path.append(current)
            indices.append(len(path) - 1)
            current = target
        return path, indices

    @classmethod
    def path_length(cls, path: list) -> int:
        """Return the total length of a node path in map units.

        Args:
            path: List of node coordinates.
        """
        total = 0
        for a, b in zip(path, path[1:]):
            total += cls.manhattan(a, b)
        return total
